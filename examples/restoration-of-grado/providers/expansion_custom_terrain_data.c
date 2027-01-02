#include "global.h"

#include "constants/msg.h"
#include "expansion_custom_terrain.h"

/*
 * Restoration of Grado custom terrain definitions (issue #708).
 *
 * Kept strictly in parity with examples/restoration-of-grado/data/custom_terrains.json:
 *   - Slot 0 (TERRAIN_CUSTOM_0 = 0x41): Library Bookshelf ("Shelf" / "本棚" / "书架"),
 *     impassable to all unit classes indoors, 0 combat/heal bonuses.
 *   - Slot 1 (TERRAIN_CUSTOM_1 = 0x42): Study Desk ("Desk" / "書机" / "书桌"),
 *     passable tactical cover (1 mov for infantry/magic/thief/civilian/flier/DemonKing,
 *     2 mov for heavy/mounted/animal/ballista; +10 Avo, +1 Def, +2 Res for ground units,
 *     0/0/0 for fliers).
 */

#define GRADO_BOOKSHELF_MOV_ROW \
    { -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1 }

#define GRADO_STUDY_DESK_MOV_ROW \
    {  1,  1,  2,  2,  2,  2,  2,  1,  1,  1,  2,  2,  2,  2,  1,  1,  2 }

const u8 gExpansionCustomTerrainAnyActive = 1;

const struct ExpansionCustomTerrainDef
    gExpansionCustomTerrainTable[EXPANSION_TERRAIN_CUSTOM_SLOTS] = {
    [0] = {
        .active = 1,
        .banimFallbackTerrain = TERRAIN_WALL_REGULAR,
        .nameMsgId = GRADO_MSG_UI_NAME_TERRAIN_BOOKSHELF,
        .avoidCommon = 0,
        .defenseCommon = 0,
        .resistanceCommon = 0,
        .avoidFly = 0,
        .defenseFly = 0,
        .resistanceFly = 0,
        .healAmount = 0,
        .healsStatus = 0,
        .defaultMoveCost = -1,
        .movCost = {
            [EXPANSION_TERRAIN_WEATHER_NORMAL] = GRADO_BOOKSHELF_MOV_ROW,
            [EXPANSION_TERRAIN_WEATHER_RAIN]   = GRADO_BOOKSHELF_MOV_ROW,
            [EXPANSION_TERRAIN_WEATHER_SNOW]   = GRADO_BOOKSHELF_MOV_ROW,
        },
    },
    [1] = {
        .active = 1,
        .banimFallbackTerrain = TERRAIN_FLOOR_REGULAR,
        .nameMsgId = GRADO_MSG_UI_NAME_TERRAIN_STUDY_DESK,
        .avoidCommon = 10,
        .defenseCommon = 1,
        .resistanceCommon = 2,
        .avoidFly = 0,
        .defenseFly = 0,
        .resistanceFly = 0,
        .healAmount = 0,
        .healsStatus = 0,
        .defaultMoveCost = 1,
        .movCost = {
            [EXPANSION_TERRAIN_WEATHER_NORMAL] = GRADO_STUDY_DESK_MOV_ROW,
            [EXPANSION_TERRAIN_WEATHER_RAIN]   = GRADO_STUDY_DESK_MOV_ROW,
            [EXPANSION_TERRAIN_WEATHER_SNOW]   = GRADO_STUDY_DESK_MOV_ROW,
        },
    },
};

#undef GRADO_BOOKSHELF_MOV_ROW
#undef GRADO_STUDY_DESK_MOV_ROW
