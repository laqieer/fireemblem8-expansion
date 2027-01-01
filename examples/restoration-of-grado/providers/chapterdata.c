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

/* Per-TileConfiguration metatile values (raw gBmMapBaseTiles = metatileIdx << 2). */
#define GRADO_TC1_TILE_VILLAGE_CLOSED  0x0080 /* TC1 idx 32  -> TERRAIN_VILLAGE_CLOSED */
#define GRADO_TC1_TILE_VILLAGE_RUINS   0x0DAC /* TC1 idx 875 -> TERRAIN_RUINS_REGULAR */
#define GRADO_TC1_TILE_CHEST_EMPTY     0x0004 /* TC1 idx 1   -> TERRAIN_CHEST_EMPTY */
#define GRADO_TC1_TILE_CLIFF_FISSURE   0x005C /* TC1 idx 23  -> TERRAIN_CLIFF */

#define GRADO_TC2_TILE_VILLAGE_CLOSED  0x0080 /* TC2 idx 32  -> TERRAIN_VILLAGE_CLOSED */
#define GRADO_TC2_TILE_VILLAGE_RUINS   0x0B90 /* TC2 idx 740 -> TERRAIN_RUINS_REGULAR */
#define GRADO_TC2_TILE_CHEST_EMPTY     0x0100 /* TC2 idx 64  -> TERRAIN_CHEST_EMPTY */

#define GRADO_TC6_TILE_VILLAGE_CLOSED  0x0E50 /* TC6 idx 916 -> TERRAIN_VILLAGE_CLOSED */
#define GRADO_TC6_TILE_VILLAGE_RUINS   0x0E1C /* TC6 idx 903 -> TERRAIN_RUINS_REGULAR */

#define GRADO_TC10_TILE_CHEST_EMPTY    0x0004 /* TC10 idx 1   -> TERRAIN_CHEST_EMPTY */
#define GRADO_TC10_TILE_CLEAN_FLOOR    0x0684 /* TC10 idx 417 -> TERRAIN_FLOOR_REGULAR (clean stone floor) */
#define GRADO_TC10_TILE_FLOOR          0x080C /* TC10 idx 515 -> TERRAIN_FLOOR_REGULAR */
#define GRADO_TC10_TILE_STELE_READ     0x012C /* TC10 idx 75  -> TERRAIN_FLOOR_MAGIC (illuminated Dark Shrine seal) */

static const struct MapChange sGradoEmptyMapChanges[] = {
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const u16 sGradoTc1VillageClosed1x1[] = { GRADO_TC1_TILE_VILLAGE_CLOSED };
/* Vanilla FE8 Ch4MapChanges_change_0 3x3 TC1 village ruins (metatiles 903..905, 935..937, 967..969). */
static const u16 sGradoTc1VillageRuins3x3[] = {
    0x0E1C, 0x0E20, 0x0E24,
    0x0E9C, 0x0EA0, 0x0EA4,
    0x0F1C, 0x0F20, 0x0F24,
};
static const u16 sGradoTc1ChestEmpty1x1[] = { GRADO_TC1_TILE_CHEST_EMPTY };

static const u16 sGradoTc2VillageClosed1x1[] = { GRADO_TC2_TILE_VILLAGE_CLOSED };
/* Vanilla FE8 Ch9EirikaMapChanges_change_0 3x2 TC2 town-village ruins (metatiles 740..742, 772..774). */
static const u16 sGradoTc2VillageRuins3x2[] = {
    0x0B90, 0x0B94, 0x0B98,
    0x0C10, 0x0C14, 0x0C18,
};
static const u16 sGradoTc2ChestEmpty1x1[] = { GRADO_TC2_TILE_CHEST_EMPTY };

static const u16 sGradoTc6VillageClosed1x1[] = { GRADO_TC6_TILE_VILLAGE_CLOSED };
/* Vanilla FE8 Ch15MapChanges_change_0 3x3 TC6 desert-village ruins (metatiles 946..948, 978..980, 1010..1012). */
static const u16 sGradoTc6VillageRuins3x3[] = {
    0x0EC8, 0x0ECC, 0x0ED0,
    0x0F48, 0x0F4C, 0x0F50,
    0x0FC8, 0x0FCC, 0x0FD0,
};

static const u16 sGradoTc10ChestEmpty1x1[] = { GRADO_TC10_TILE_CHEST_EMPTY };
static const u16 sGradoTc10Closed1x1[]     = { GRADO_TC10_TILE_FLOOR };
static const u16 sGradoTc10Closed1x2[]     = { 0x0000, GRADO_TC10_TILE_FLOOR };
/* Reading the CH-17 prayer stele pillar at (13,2) illuminates it to magic floor (75)
 * and clears the adjacent west-shadow floor (416 -> 417) at (14,2) so no unbacked shadow remains. */
static const u16 sGradoTc10Stele2x1[]      = {
    GRADO_TC10_TILE_STELE_READ, GRADO_TC10_TILE_CLEAN_FLOOR,
};
static const u16 sGradoTc10Stele2x2[]      = {
    0x0000,                     0x0000,
    GRADO_TC10_TILE_STELE_READ, GRADO_TC10_TILE_CLEAN_FLOOR,
};

/*
 * CH-01 (17x12, TC1) village map changes:
 *   Pillage 3x3 entries precede visit-closure 1x1 entries so GetMapChangeIdAt's
 *   last-match scan returns the ruins ID at (x, y-1) and the closure ID at (x, y).
 */
static const struct MapChange sGradoCh01MapChanges[] = {
    { .id = 0, .xOrigin = 4,  .yOrigin = 2, .xSize = 3, .ySize = 3, .data = sGradoTc1VillageRuins3x3 },
    { .id = 1, .xOrigin = 10, .yOrigin = 5, .xSize = 3, .ySize = 3, .data = sGradoTc1VillageRuins3x3 },
    { .id = 2, .xOrigin = 5,  .yOrigin = 4, .xSize = 1, .ySize = 1, .data = sGradoTc1VillageClosed1x1 },
    { .id = 3, .xOrigin = 11, .yOrigin = 7, .xSize = 1, .ySize = 1, .data = sGradoTc1VillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-02 (16x12, TC10 Grado Keep) east treasury chest (14,5) open-chest map change. */
static const struct MapChange sGradoCh02MapChanges[] = {
    { .id = 0, .xOrigin = 14, .yOrigin = 5, .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/*
 * CH-04 (18x13, TC1) village & chest map changes:
 *   Village (9,5): pillage 3x3 ruins ID 0 at (8..10, 3..5), visit closure ID 1 at (9,5).
 *   Chest (14,3): empty chest ID 2 at (14,3).
 */
static const struct MapChange sGradoCh04MapChanges[] = {
    { .id = 0, .xOrigin = 8,  .yOrigin = 3, .xSize = 3, .ySize = 3, .data = sGradoTc1VillageRuins3x3 },
    { .id = 1, .xOrigin = 9,  .yOrigin = 5, .xSize = 1, .ySize = 1, .data = sGradoTc1VillageClosed1x1 },
    { .id = 2, .xOrigin = 14, .yOrigin = 3, .xSize = 1, .ySize = 1, .data = sGradoTc1ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-05 (17x12, TC10 Grado Keep) archive chests + indoor Steward stairwell (3,2). */
static const struct MapChange sGradoCh05MapChanges[] = {
    { .id = 0, .xOrigin = 8,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 1, .xOrigin = 13, .yOrigin = 1,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 2, .xOrigin = 13, .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 3, .xOrigin = 3,  .yOrigin = 1,  .xSize = 1, .ySize = 2, .data = sGradoTc10Closed1x2 },
    { .id = 4, .xOrigin = 3,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc10Closed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-05X (15x11, TC10 Grado Dark Shrine) royal study chests. */
static const struct MapChange sGradoCh05xMapChanges[] = {
    { .id = 0, .xOrigin = 3,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 1, .xOrigin = 10, .yOrigin = 9,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-06 (24x16, TC2 Town) north (5,2) and south (16,14) 3x2 village map changes. */
static const struct MapChange sGradoCh06MapChanges[] = {
    { .id = 0, .xOrigin = 4,  .yOrigin = 1,  .xSize = 3, .ySize = 2, .data = sGradoTc2VillageRuins3x2 },
    { .id = 1, .xOrigin = 15, .yOrigin = 13,  .xSize = 3, .ySize = 2, .data = sGradoTc2VillageRuins3x2 },
    { .id = 2, .xOrigin = 5,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc2VillageClosed1x1 },
    { .id = 3, .xOrigin = 16, .yOrigin = 14, .xSize = 1, .ySize = 1, .data = sGradoTc2VillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-08 (24x18, TC6 Desert) Salt Road 3x3 village (10,12) pillage & closure map changes. */
static const struct MapChange sGradoCh08MapChanges[] = {
    { .id = 0, .xOrigin = 9,  .yOrigin = 10,  .xSize = 3, .ySize = 3, .data = sGradoTc6VillageRuins3x3 },
    { .id = 1, .xOrigin = 10,  .yOrigin = 12, .xSize = 1, .ySize = 1, .data = sGradoTc6VillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-09 (22x16, TC2 Town) village (2,3) pillage 3x2 + visit-closure 1x1 map changes. */
static const struct MapChange sGradoCh09MapChanges[] = {
    { .id = 0, .xOrigin = 1, .yOrigin = 2, .xSize = 3, .ySize = 2, .data = sGradoTc2VillageRuins3x2 },
    { .id = 1, .xOrigin = 2, .yOrigin = 3, .xSize = 1, .ySize = 1, .data = sGradoTc2VillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-10 (22x16, TC10 Grado Keep) north archive vault chests. */
static const struct MapChange sGradoCh10MapChanges[] = {
    { .id = 0, .xOrigin = 2,  .yOrigin = 1, .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 1, .xOrigin = 16, .yOrigin = 1, .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-12 (24x17, TC10 Grado Dark Shrine) sanctum chests. */
static const struct MapChange sGradoCh12MapChanges[] = {
    { .id = 0, .xOrigin = 2,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 1, .xOrigin = 21, .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 2, .xOrigin = 21, .yOrigin = 14, .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-13 (24x18, TC1 Sunset Mountain Pass) 3x3 village (2,2) map changes. */
static const struct MapChange sGradoCh13MapChanges[] = {
    { .id = 0, .xOrigin = 1, .yOrigin = 0, .xSize = 3, .ySize = 3, .data = sGradoTc1VillageRuins3x3 },
    { .id = 1, .xOrigin = 2, .yOrigin = 2, .xSize = 1, .ySize = 1, .data = sGradoTc1VillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-14 (25x17, TC2 Hometown) 3x2 village (2,15) and Ocean Seal chest (21,2). */
static const struct MapChange sGradoCh14MapChanges[] = {
    { .id = 0, .xOrigin = 1,  .yOrigin = 14,  .xSize = 3, .ySize = 2, .data = sGradoTc2VillageRuins3x2 },
    { .id = 1, .xOrigin = 2,  .yOrigin = 15, .xSize = 1, .ySize = 1, .data = sGradoTc2VillageClosed1x1 },
    { .id = 2, .xOrigin = 21, .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc2ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-15 (24x16, TC2 Night Town) Physic chest (20,2) open-chest map change. */
static const struct MapChange sGradoCh15MapChanges[] = {
    { .id = 0, .xOrigin = 20, .yOrigin = 2, .xSize = 1, .ySize = 1, .data = sGradoTc2ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-16 (26x18, TC1 Twilight Rift) Southern Fissure aftershock map changes (TC1 idx 23 << 2 = 0x005C, TERRAIN_CLIFF):
 * Twin fissures tearing open flanking the central (y=8) road at (11..12, 7) and (11..12, 9) on Turn 4 quake,
 * plus vault chest (22,14) open-chest tile change. */
static const u16 sGradoCh16NorthFissureTiles[] = { GRADO_TC1_TILE_CLIFF_FISSURE, GRADO_TC1_TILE_CLIFF_FISSURE };
static const u16 sGradoCh16SouthFissureTiles[] = { GRADO_TC1_TILE_CLIFF_FISSURE, GRADO_TC1_TILE_CLIFF_FISSURE };

static const struct MapChange sGradoCh16MapChanges[] = {
    {
        .id = 0,
        .xOrigin = 11,
        .yOrigin = 7,
        .xSize = 2,
        .ySize = 1,
        .data = sGradoCh16NorthFissureTiles,
    },
    {
        .id = 1,
        .xOrigin = 11,
        .yOrigin = 9,
        .xSize = 2,
        .ySize = 1,
        .data = sGradoCh16SouthFissureTiles,
    },
    {
        .id = 2,
        .xOrigin = 22,
        .yOrigin = 14,
        .xSize = 1,
        .ySize = 1,
        .data = sGradoTc1ChestEmpty1x1,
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

/* CH-17 (26x18, TC10 Grado Dark Shrine) prayer stele pillar (13,2) + adjacent west shadow (14,2) and relic chests (3,2), (22,2), (22,15). */
static const struct MapChange sGradoCh17MapChanges[] = {
    { .id = 0, .xOrigin = 13, .yOrigin = 1,  .xSize = 2, .ySize = 2, .data = sGradoTc10Stele2x2 },
    { .id = 1, .xOrigin = 13, .yOrigin = 2,  .xSize = 2, .ySize = 1, .data = sGradoTc10Stele2x1 },
    { .id = 2, .xOrigin = 3,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 3, .xOrigin = 22, .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = 4, .xOrigin = 22, .yOrigin = 15, .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-18 (26x18, TC10 Grado Keep) Elwin holding cell stairwell (22,14) visit-closure map changes. */
static const struct MapChange sGradoCh18MapChanges[] = {
    { .id = 0, .xOrigin = 22, .yOrigin = 13,  .xSize = 1, .ySize = 2, .data = sGradoTc10Closed1x2 },
    { .id = 1, .xOrigin = 22, .yOrigin = 14, .xSize = 1, .ySize = 1, .data = sGradoTc10Closed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-18X (24x17, TC10 Grado Dark Shrine) chest (12,14) open-chest map change. */
static const struct MapChange sGradoCh18xMapChanges[] = {
    { .id = 0, .xOrigin = 12, .yOrigin = 14, .xSize = 1, .ySize = 1, .data = sGradoTc10ChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const struct ROMChapterData sGradoCh00ChapterData = {
    .internalName = "GRADO_CH00",
    .map = {
        .obj1Id = 121,       /* ObjectType10 (Grado Keep) */
        .obj2Id = 0,
        .paletteId = 122,    /* MapPalette18 (Grado Keep) */
        .tileConfigId = 123, /* TileConfiguration10 (Grado Keep) */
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
        [MAP_BGM_BLUE] = SONG_CONFRONT_THE_PAST,
        [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_HECTOR] = SONG_CONFRONT_THE_PAST,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_GREEN_ALT] = SONG_CONFRONT_THE_PAST,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_SORROW,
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
        .obj1Id = 121,       /* ObjectType10 (Grado Keep) */
        .obj2Id = 0,
        .paletteId = 122,    /* MapPalette18 (Grado Keep) */
        .tileConfigId = 123, /* TileConfiguration10 (Grado Keep) */
        .mainLayerId = 11,   /* Ch2Map -> examples/restoration-of-grado/assets/maps/CH02.tmx */
        .objAnimId = 0,
        .paletteAnimId = 0,
        .changeLayerId = 12,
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
        [MAP_BGM_GREEN] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_HECTOR] = SONG_TRUTH_DESPAIR_AND_HOPE,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_LEGACY,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_02,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_02,
    .mapEventDataId = 13,
    .gmapEventId = 3,
    .prepScreenNumber = 4,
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
        [MAP_BGM_BLUE] = SONG_DETERMINATION,
        [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_HECTOR] = SONG_DETERMINATION,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_LOST_HEART,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_01,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_01,
    .mapEventDataId = 10,
    .gmapEventId = 2,
    .prepScreenNumber = 2,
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
        .obj1Id = 1,         /* ObjectType1 (Sunset Mountain Plateau) */
        .obj2Id = 0,
        .paletteId = 56,     /* MapPalette6 (Sunset Mountains) */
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
        [MAP_BGM_BLUE] = SONG_FOLLOW_ME,
        [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_HECTOR] = SONG_FOLLOW_ME,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_INDIGNATION,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_03,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_03,
    .mapEventDataId = 20,
    .gmapEventId = 4,
    .prepScreenNumber = 6,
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
        .obj1Id = 1,         /* ObjectType1 (Ash-Dusk Ruined Village/Escape Highway) */
        .obj2Id = 0,
        .paletteId = 76,     /* MapPalette10 (Dusk/Ashes) */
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
        [MAP_BGM_BLUE] = SONG_SHADOWS_APPROACH,
        [MAP_BGM_RED] = SONG_TWISTED_SHADOWS_B,
        [MAP_BGM_GREEN] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_HECTOR] = SONG_SHADOWS_APPROACH,
        [MAP_BGM_RED_HECTOR] = SONG_TWISTED_SHADOWS_B,
        [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW,
        [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_SORROW,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_04,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_04,
    .mapEventDataId = 23,
    .gmapEventId = 5,
    .prepScreenNumber = 8,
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
    .map = { .obj1Id = 121, .paletteId = 122, .tileConfigId = 123, .mainLayerId = 27, .objAnimId = 0, .changeLayerId = 29 },
    .hasPrepScreen = TRUE, .chapTitleId = 5, .chapTitleIdInHectorStory = 5,
    .initialPosX = 2, .initialPosY = 5, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_SHADOWS_APPROACH, [MAP_BGM_RED] = SONG_ASSAULT, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_SHADOWS_APPROACH, [MAP_BGM_RED_HECTOR] = SONG_ASSAULT, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_LYON, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_05, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_05,
    .mapEventDataId = 30, .gmapEventId = 6,
    .prepScreenNumber = 10, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_05, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_05,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 15, .destPosY = 5,
};

static const struct ROMChapterData sGradoCh05xChapterData = {
    .internalName = "GRADO_CH05X",
    .map = { .obj1Id = 121, .paletteId = 230, .tileConfigId = 123, .mainLayerId = 31, .objAnimId = 0, .changeLayerId = 32 },
    .hasPrepScreen = TRUE, .chapTitleId = 6, .chapTitleIdInHectorStory = 6,
    .initialPosX = 2, .initialPosY = 5, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_CONFRONT_THE_PAST, [MAP_BGM_RED] = SONG_TWISTED_SHADOWS_B, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_CONFRONT_THE_PAST, [MAP_BGM_RED_HECTOR] = SONG_TWISTED_SHADOWS_B, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_LYON_ORGAN_ARRANGEMENT, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_05X, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_05X,
    .mapEventDataId = 33, .gmapEventId = 7,
    .prepScreenNumber = 11, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_05X, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_05X,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh06ChapterData = {
    .internalName = "GRADO_CH06",
    .map = { .obj1Id = 14, .paletteId = 15, .tileConfigId = 16, .mainLayerId = 34, .objAnimId = 18, .changeLayerId = 35 },
    .hasPrepScreen = TRUE, .chapTitleId = 7, .chapTitleIdInHectorStory = 7,
    .initialPosX = 2, .initialPosY = 6, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_RISE_ABOVE, [MAP_BGM_RED] = SONG_ASSAULT, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_RISE_ABOVE, [MAP_BGM_RED_HECTOR] = SONG_ASSAULT, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_06, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_06,
    .mapEventDataId = 36, .gmapEventId = 8,
    .prepScreenNumber = 12, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_06, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_06,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 22, .destPosY = 8,
};

static const struct ROMChapterData sGradoCh07ChapterData = {
    .internalName = "GRADO_CH07",
    .map = { .obj1Id = 46, .paletteId = 47, .tileConfigId = 48, .mainLayerId = 37, .objAnimId = 0, .changeLayerId = 38 },
    .hasPrepScreen = TRUE, .chapTitleId = 8, .chapTitleIdInHectorStory = 8,
    .initialPosX = 8, .initialPosY = 11, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DETERMINATION, [MAP_BGM_RED] = SONG_ASSAULT, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_DETERMINATION, [MAP_BGM_RED_HECTOR] = SONG_ASSAULT, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_LEGACY, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_07, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_07,
    .mapEventDataId = 39, .gmapEventId = 9,
    .prepScreenNumber = 14, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_07, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_07,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh08ChapterData = {
    .internalName = "GRADO_CH08",
    .map = { .obj1Id = 66, .paletteId = 67, .tileConfigId = 68, .mainLayerId = 40, .objAnimId = 5, .changeLayerId = 41 },
    .hasPrepScreen = TRUE, .chapTitleId = 9, .chapTitleIdInHectorStory = 9,
    .initialPosX = 4, .initialPosY = 11, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DETERMINATION, [MAP_BGM_RED] = SONG_ASSAULT, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_DETERMINATION, [MAP_BGM_RED_HECTOR] = SONG_ASSAULT, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_TENSION, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_08, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_08,
    .mapEventDataId = 42, .gmapEventId = 10,
    .prepScreenNumber = 16, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_08, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_08,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 15, .destPosY = 6,
};

static const struct ROMChapterData sGradoCh09ChapterData = {
    .internalName = "GRADO_CH09",
    .map = { .obj1Id = 14, .paletteId = 15, .tileConfigId = 16, .mainLayerId = 43, .objAnimId = 18, .changeLayerId = 44 },
    .hasPrepScreen = TRUE, .chapTitleId = 10, .chapTitleIdInHectorStory = 10,
    .initialPosX = 7, .initialPosY = 8, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_SHADOWS_APPROACH, [MAP_BGM_RED] = SONG_ASSAULT, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_SHADOWS_APPROACH, [MAP_BGM_RED_HECTOR] = SONG_ASSAULT, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_TENSION, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_09, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_09,
    .mapEventDataId = 45, .gmapEventId = 11,
    .prepScreenNumber = 18, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_09, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_09,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 8, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh10ChapterData = {
    .internalName = "GRADO_CH10",
    .map = { .obj1Id = 121, .paletteId = 122, .tileConfigId = 123, .mainLayerId = 49, .objAnimId = 0, .changeLayerId = 50 },
    .hasPrepScreen = TRUE, .chapTitleId = 11, .chapTitleIdInHectorStory = 11,
    .initialPosX = 8, .initialPosY = 5, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED_HECTOR] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_10, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_10,
    .mapEventDataId = 51, .gmapEventId = 12,
    .prepScreenNumber = 20, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_10, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_10,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 10, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh11ChapterData = {
    .internalName = "GRADO_CH11",
    .map = { .obj1Id = 1, .paletteId = 76, .tileConfigId = 3, .mainLayerId = 53, .objAnimId = 5, .changeLayerId = 54 },
    .hasPrepScreen = TRUE, .chapTitleId = 12, .chapTitleIdInHectorStory = 12,
    .initialPosX = 2, .initialPosY = 6, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_RISE_ABOVE, [MAP_BGM_RED] = SONG_ASSAULT, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_RISE_ABOVE, [MAP_BGM_RED_HECTOR] = SONG_ASSAULT, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_GRIM_JOURNEY, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_11, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_11,
    .mapEventDataId = 55, .gmapEventId = 13,
    .prepScreenNumber = 22, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_11, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_11,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 24, .destPosY = 8,
};

static const struct ROMChapterData sGradoCh12ChapterData = {
    .internalName = "GRADO_CH12",
    .map = { .obj1Id = 121, .paletteId = 230, .tileConfigId = 123, .mainLayerId = 57, .objAnimId = 0, .changeLayerId = 58 },
    .hasPrepScreen = TRUE, .chapTitleId = 13, .chapTitleIdInHectorStory = 13,
    .initialPosX = 8, .initialPosY = 10, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_CONFRONT_THE_PAST, [MAP_BGM_RED] = SONG_ENVOY_FROM_THE_DARK, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_CONFRONT_THE_PAST, [MAP_BGM_RED_HECTOR] = SONG_ENVOY_FROM_THE_DARK, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_LYON_ORGAN_ARRANGEMENT, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_12, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_12,
    .mapEventDataId = 59, .gmapEventId = 14,
    .prepScreenNumber = 24, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_12, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_12,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh13ChapterData = {
    .internalName = "GRADO_CH13",
    .map = { .obj1Id = 1, .paletteId = 56, .tileConfigId = 3, .mainLayerId = 63, .objAnimId = 5, .changeLayerId = 64 },
    .hasPrepScreen = TRUE, .chapTitleId = 14, .chapTitleIdInHectorStory = 14,
    .initialPosX = 3, .initialPosY = 9, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_FOLLOW_ME, [MAP_BGM_RED] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_FOLLOW_ME, [MAP_BGM_RED_HECTOR] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_INDIGNATION, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_13, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_13,
    .mapEventDataId = 65, .gmapEventId = 15,
    .prepScreenNumber = 26, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_13, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_13,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh14ChapterData = {
    .internalName = "GRADO_CH14",
    .map = { .obj1Id = 14, .paletteId = 15, .tileConfigId = 16, .mainLayerId = 69, .objAnimId = 18, .changeLayerId = 70 },
    .hasPrepScreen = TRUE, .chapTitleId = 15, .chapTitleIdInHectorStory = 15,
    .initialPosX = 2, .initialPosY = 6, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DETERMINATION, [MAP_BGM_RED] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_DETERMINATION, [MAP_BGM_RED_HECTOR] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_LOST_HEART, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_14, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_14,
    .mapEventDataId = 71, .gmapEventId = 16,
    .prepScreenNumber = 28, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_14, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_14,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 22, .destPosY = 2,
};

static const struct ROMChapterData sGradoCh15ChapterData = {
    .internalName = "GRADO_CH15",
    .map = { .obj1Id = 14, .paletteId = 114, .tileConfigId = 16, .mainLayerId = 73, .objAnimId = 18, .changeLayerId = 74 },
    .hasPrepScreen = TRUE, .chapTitleId = 16, .chapTitleIdInHectorStory = 16,
    .initialPosX = 2, .initialPosY = 5, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED_HECTOR] = SONG_FROM_THE_DARKNESS, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_15, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_15,
    .mapEventDataId = 75, .gmapEventId = 17,
    .prepScreenNumber = 30, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_15, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_15,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 9, .destPosX = 21, .destPosY = 7,
};

static const struct ROMChapterData sGradoCh16ChapterData = {
    .internalName = "GRADO_CH16",
    .map = { .obj1Id = 1, .paletteId = 91, .tileConfigId = 3, .mainLayerId = 77, .objAnimId = 5, .changeLayerId = 78 },
    .hasPrepScreen = TRUE, .chapTitleId = 17, .chapTitleIdInHectorStory = 17,
    .initialPosX = 12, .initialPosY = 6, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_SHADOWS_APPROACH, [MAP_BGM_RED] = SONG_TWISTED_SHADOWS_B, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_SHADOWS_APPROACH, [MAP_BGM_RED_HECTOR] = SONG_TWISTED_SHADOWS_B, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_TENSION, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_16, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_16,
    .mapEventDataId = 79, .gmapEventId = 18,
    .prepScreenNumber = 32, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_16, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_16,
    .goalWindowDataType = GOAL_TYPE_SPECIAL, .destPosX = 1, .destPosY = 8,
};

static const struct ROMChapterData sGradoCh17ChapterData = {
    .internalName = "GRADO_CH17",
    .map = { .obj1Id = 121, .paletteId = 230, .tileConfigId = 123, .mainLayerId = 83, .objAnimId = 0, .changeLayerId = 84 },
    .hasPrepScreen = TRUE, .chapTitleId = 18, .chapTitleIdInHectorStory = 18,
    .initialPosX = 9, .initialPosY = 11, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_LAND_OF_PROMISE, [MAP_BGM_RED] = SONG_TWISTED_SHADOWS_A, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_LAND_OF_PROMISE, [MAP_BGM_RED_HECTOR] = SONG_TWISTED_SHADOWS_A, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_LEGACY, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_17, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_17,
    .mapEventDataId = 86, .gmapEventId = 19,
    .prepScreenNumber = 34, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_17, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_17,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh18ChapterData = {
    .internalName = "GRADO_CH18",
    .map = { .obj1Id = 121, .paletteId = 122, .tileConfigId = 123, .mainLayerId = 88, .objAnimId = 0, .changeLayerId = 89 },
    .hasPrepScreen = TRUE, .chapTitleId = 19, .chapTitleIdInHectorStory = 19,
    .initialPosX = 9, .initialPosY = 4, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED] = SONG_TWISTED_SHADOWS_A, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED_HECTOR] = SONG_TWISTED_SHADOWS_A, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_RAID, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_18, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_18,
    .mapEventDataId = 90, .gmapEventId = 20,
    .prepScreenNumber = 36, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_18, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_18,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 10, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoCh18xChapterData = {
    .internalName = "GRADO_CH18X",
    .map = { .obj1Id = 121, .paletteId = 230, .tileConfigId = 123, .mainLayerId = 92, .objAnimId = 0, .changeLayerId = 93 },
    .hasPrepScreen = TRUE, .chapTitleId = 20, .chapTitleIdInHectorStory = 20,
    .initialPosX = 9, .initialPosY = 6, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_CONFRONT_THE_PAST, [MAP_BGM_RED] = SONG_ENVOY_FROM_THE_DARK, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_CONFRONT_THE_PAST, [MAP_BGM_RED_HECTOR] = SONG_ENVOY_FROM_THE_DARK, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_LYON, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_18X, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_18X,
    .mapEventDataId = 94, .gmapEventId = 21,
    .prepScreenNumber = 37, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_18X, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_18X,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 9, .destPosX = 0xFF, .destPosY = 0,
};

static const struct ROMChapterData sGradoChFinalChapterData = {
    .internalName = "GRADO_CHFINAL",
    .map = { .obj1Id = 95, .paletteId = 96, .tileConfigId = 97, .mainLayerId = 98, .objAnimId = 0, .changeLayerId = 99 },
    .hasPrepScreen = TRUE, .chapTitleId = 21, .chapTitleIdInHectorStory = 21,
    .initialPosX = 9, .initialPosY = 12, .easyModeLevelMalus = 3, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_THE_FINAL_BATTLE, [MAP_BGM_RED] = SONG_TWISTED_SHADOWS_A, [MAP_BGM_GREEN] = SONG_BINDING_VOW, [MAP_BGM_BLUE_HECTOR] = SONG_THE_FINAL_BATTLE, [MAP_BGM_RED_HECTOR] = SONG_TWISTED_SHADOWS_A, [MAP_BGM_GREEN_HECTOR] = SONG_BINDING_VOW, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_THE_PRINCES_DESPAIR, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_FINAL, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_FINAL,
    .mapEventDataId = 100, .gmapEventId = 22,
    .prepScreenNumber = 38, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_FINAL, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_FINAL,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS, .destPosX = 0xFF, .destPosY = 0,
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
    if (chIndex == CHAPTER_L_2)
        return sGradoCh02MapChanges;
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
