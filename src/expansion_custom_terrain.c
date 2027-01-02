#include "global.h"

#ifdef MODERN
#include "bm.h"

#define EXPANSION_CUSTOM_TERRAIN_IMPL
#include "expansion_custom_terrain.h"

/* Enforce exact fit inside gWorkingTerrainMoveCosts's 0x50-byte IWRAM slot
 * (0x004BB0..0x004BFF in linker/iwram.ld). */
typedef char ExpansionCustomTerrainCapacityCheck[
    (EXPANSION_TERRAIN_CUSTOM_BASE == 0x41 && EXPANSION_TERRAIN_MAX == 0x50) ? 1 : -1
];

struct MoveCostTableIdentity
{
    const s8 * table;
    u8 profile;
    u8 weather;
};

static const struct MoveCostTableIdentity sMoveCostTableMap[] = {
    { TerrainTable_MovCost_CommonT2Normal,  EXPANSION_MOVE_PROFILE_COMMON_T2,  EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_CommonT1Normal,  EXPANSION_MOVE_PROFILE_COMMON_T1,  EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_ArmorNormal,     EXPANSION_MOVE_PROFILE_ARMOR,      EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_FighterNormal,   EXPANSION_MOVE_PROFILE_FIGHTER,    EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_BerserkerNormal, EXPANSION_MOVE_PROFILE_BERSERKER,  EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_BrigandNormal,   EXPANSION_MOVE_PROFILE_BRIGAND,    EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_PirateNormal,    EXPANSION_MOVE_PROFILE_PIRATE,     EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_ThiefNormal,     EXPANSION_MOVE_PROFILE_THIEF,      EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_MagicNormal,     EXPANSION_MOVE_PROFILE_MAGIC,      EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_CivilianNormal,  EXPANSION_MOVE_PROFILE_CIVILIAN,   EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_HorseT1Normal,   EXPANSION_MOVE_PROFILE_HORSE_T1,   EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_HorseT2Normal,   EXPANSION_MOVE_PROFILE_HORSE_T2,   EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_AnimalT1Normal,  EXPANSION_MOVE_PROFILE_ANIMAL_T1,  EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_AnimalT2Normal,  EXPANSION_MOVE_PROFILE_ANIMAL_T2,  EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_FlyNormal,       EXPANSION_MOVE_PROFILE_FLY,        EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainTable_MovCost_DemonKing,       EXPANSION_MOVE_PROFILE_DEMON_KING, EXPANSION_TERRAIN_WEATHER_NORMAL },
    { TerrainMoveCost_Ballista,             EXPANSION_MOVE_PROFILE_BALLISTA,   EXPANSION_TERRAIN_WEATHER_NORMAL },

    { TerrainTable_MovCost_CommonT2Rain,    EXPANSION_MOVE_PROFILE_COMMON_T2,  EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_CommonT1Rain,    EXPANSION_MOVE_PROFILE_COMMON_T1,  EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_ArmorRain,       EXPANSION_MOVE_PROFILE_ARMOR,      EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_FighterRain,     EXPANSION_MOVE_PROFILE_FIGHTER,    EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_BerserkerRain,   EXPANSION_MOVE_PROFILE_BERSERKER,  EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_BrigandRain,     EXPANSION_MOVE_PROFILE_BRIGAND,    EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_PirateRain,      EXPANSION_MOVE_PROFILE_PIRATE,     EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_ThiefRain,       EXPANSION_MOVE_PROFILE_THIEF,      EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_MagicRain,       EXPANSION_MOVE_PROFILE_MAGIC,      EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_CivilianRain,    EXPANSION_MOVE_PROFILE_CIVILIAN,   EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_HorseT1Rain,     EXPANSION_MOVE_PROFILE_HORSE_T1,   EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_HorseT2Rain,     EXPANSION_MOVE_PROFILE_HORSE_T2,   EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_AnimalT1Rain,    EXPANSION_MOVE_PROFILE_ANIMAL_T1,  EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_AnimalT2Rain,    EXPANSION_MOVE_PROFILE_ANIMAL_T2,  EXPANSION_TERRAIN_WEATHER_RAIN },
    { TerrainTable_MovCost_FlyRain,         EXPANSION_MOVE_PROFILE_FLY,        EXPANSION_TERRAIN_WEATHER_RAIN },

    { TerrainTable_MovCost_CommonT2Snow,    EXPANSION_MOVE_PROFILE_COMMON_T2,  EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_CommonT1Snow,    EXPANSION_MOVE_PROFILE_COMMON_T1,  EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_ArmorSnow,       EXPANSION_MOVE_PROFILE_ARMOR,      EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_FighterSnow,     EXPANSION_MOVE_PROFILE_FIGHTER,    EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_BerserkerSnow,   EXPANSION_MOVE_PROFILE_BERSERKER,  EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_BrigandSnow,     EXPANSION_MOVE_PROFILE_BRIGAND,    EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_PirateSnow,      EXPANSION_MOVE_PROFILE_PIRATE,     EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_ThiefSnow,       EXPANSION_MOVE_PROFILE_THIEF,      EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_MagicSnow,       EXPANSION_MOVE_PROFILE_MAGIC,      EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_CivilianSnow,    EXPANSION_MOVE_PROFILE_CIVILIAN,   EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_HorseT1Snow,     EXPANSION_MOVE_PROFILE_HORSE_T1,   EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_HorseT2Snow,     EXPANSION_MOVE_PROFILE_HORSE_T2,   EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_AnimalT1Snow,    EXPANSION_MOVE_PROFILE_ANIMAL_T1,  EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_AnimalT2Snow,    EXPANSION_MOVE_PROFILE_ANIMAL_T2,  EXPANSION_TERRAIN_WEATHER_SNOW },
    { TerrainTable_MovCost_FlySnow,         EXPANSION_MOVE_PROFILE_FLY,        EXPANSION_TERRAIN_WEATHER_SNOW },
};

static u8 CurrentTerrainWeather(void)
{
    switch (gPlaySt.chapterWeatherId)
    {
    case WEATHER_RAIN:
        return EXPANSION_TERRAIN_WEATHER_RAIN;
    case WEATHER_SNOW:
    case WEATHER_SNOWSTORM:
        return EXPANSION_TERRAIN_WEATHER_SNOW;
    default:
        return EXPANSION_TERRAIN_WEATHER_NORMAL;
    }
}

static int ResolveMoveCostTable(const s8 * mct, u8 * outProfile, u8 * outWeather)
{
    unsigned i;

    if (mct == NULL)
        return 0;

    for (i = 0; i < ARRAY_COUNT(sMoveCostTableMap); ++i)
    {
        if (sMoveCostTableMap[i].table == mct)
        {
            *outProfile = sMoveCostTableMap[i].profile;
            /* DemonKing and Ballista share one pointer across all weather states,
             * so resolve live chapter weather explicitly for those two profiles. */
            if (*outProfile == EXPANSION_MOVE_PROFILE_DEMON_KING
                || *outProfile == EXPANSION_MOVE_PROFILE_BALLISTA)
                *outWeather = CurrentTerrainWeather();
            else
                *outWeather = sMoveCostTableMap[i].weather;
            return 1;
        }
    }

    return 0;
}

const struct ExpansionCustomTerrainDef * ExpansionCustomTerrain_GetDef(int terrainId)
{
    int slot;

    if (terrainId < EXPANSION_TERRAIN_CUSTOM_BASE || terrainId >= EXPANSION_TERRAIN_MAX)
        return NULL;

    slot = terrainId - EXPANSION_TERRAIN_CUSTOM_BASE;
    if (!gExpansionCustomTerrainTable[slot].active)
        return NULL;

    return &gExpansionCustomTerrainTable[slot];
}

s8 ExpansionCustomTerrain_GetMoveCost(const s8 * mct, int terrainId)
{
    const struct ExpansionCustomTerrainDef * def;
    u8 profile;
    u8 weather;

    if (mct != NULL && (unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return mct[terrainId];

    def = ExpansionCustomTerrain_GetDef(terrainId);
    if (def == NULL)
        return -1;

    if (ResolveMoveCostTable(mct, &profile, &weather))
        return def->movCost[weather][profile];

    return def->defaultMoveCost;
}

/* 0 = uninitialized, 1 = inactive & gWorkingTerrainMoveCosts[0x41..0x4F] == 0xFF,
 * 2 = inactive & gWorkingTerrainMoveCosts[0x41..0x4F] == 1,
 * 3 = >=1 active custom terrain (always resolve per-unit/weather). */
EWRAM_DATA u8 gExpansionCustomTerrainInactiveState = 0;

static int AnyCustomTerrainActive(void)
{
    int slot;

    if (gExpansionCustomTerrainInactiveState == 3)
        return 1;
    if (gExpansionCustomTerrainInactiveState == 1 || gExpansionCustomTerrainInactiveState == 2)
        return 0;

    for (slot = 0; slot < EXPANSION_TERRAIN_CUSTOM_SLOTS; ++slot)
    {
        if (gExpansionCustomTerrainTable[slot].active)
        {
            gExpansionCustomTerrainInactiveState = 3;
            return 1;
        }
    }

    return 0;
}

void ExpansionCustomTerrain_FillWorkingMoveCosts(const s8 * mct, u8 * workingCosts)
{
    int slot;
    u8 profile = 0;
    u8 weather = 0;
    int resolved = 0;
    int matched = 0;

    if (workingCosts == NULL)
        return;

    if (!AnyCustomTerrainActive())
    {
        for (slot = 0; slot < EXPANSION_TERRAIN_CUSTOM_SLOTS; ++slot)
            workingCosts[EXPANSION_TERRAIN_CUSTOM_BASE + slot] = (u8)-1;
        if (gWorkingTerrainMoveCosts != NULL && workingCosts == gWorkingTerrainMoveCosts)
            gExpansionCustomTerrainInactiveState = 1;
        return;
    }

    for (slot = 0; slot < EXPANSION_TERRAIN_CUSTOM_SLOTS; ++slot)
    {
        const struct ExpansionCustomTerrainDef * def = &gExpansionCustomTerrainTable[slot];
        s8 cost;

        if (!def->active)
        {
            workingCosts[EXPANSION_TERRAIN_CUSTOM_BASE + slot] = (u8)-1;
            continue;
        }
        if (!resolved)
        {
            matched = ResolveMoveCostTable(mct, &profile, &weather);
            resolved = 1;
        }
        cost = matched ? def->movCost[weather][profile] : def->defaultMoveCost;
        workingCosts[EXPANSION_TERRAIN_CUSTOM_BASE + slot] = (u8)cost;
    }
}

void ExpansionCustomTerrain_FillWorkingMoveCostsPassableWalls(const s8 * mct, u8 * workingCosts)
{
    int slot;
    u8 profile = 0;
    u8 weather = 0;
    int resolved = 0;
    int matched = 0;

    if (workingCosts == NULL)
        return;

    if (!AnyCustomTerrainActive())
    {
        for (slot = 0; slot < EXPANSION_TERRAIN_CUSTOM_SLOTS; ++slot)
            workingCosts[EXPANSION_TERRAIN_CUSTOM_BASE + slot] = 1;
        if (gWorkingTerrainMoveCosts != NULL && workingCosts == gWorkingTerrainMoveCosts)
            gExpansionCustomTerrainInactiveState = 2;
        return;
    }

    for (slot = 0; slot < EXPANSION_TERRAIN_CUSTOM_SLOTS; ++slot)
    {
        const struct ExpansionCustomTerrainDef * def = &gExpansionCustomTerrainTable[slot];
        s8 cost;

        if (!def->active)
        {
            workingCosts[EXPANSION_TERRAIN_CUSTOM_BASE + slot] = 1;
            continue;
        }
        if (!resolved)
        {
            matched = ResolveMoveCostTable(mct, &profile, &weather);
            resolved = 1;
        }
        cost = matched ? def->movCost[weather][profile] : def->defaultMoveCost;
        workingCosts[EXPANSION_TERRAIN_CUSTOM_BASE + slot] = (cost >= 1) ? (u8)cost : 1;
    }
}

s8 ExpansionCustomTerrain_GetAvoid(const s8 * lookup, int terrainId)
{
    const struct ExpansionCustomTerrainDef * def;

    if (lookup != NULL && (unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return lookup[terrainId];

    def = ExpansionCustomTerrain_GetDef(terrainId);
    if (def == NULL)
        return 0;

    return (lookup == TerrainTable_Avo_Fly) ? def->avoidFly : def->avoidCommon;
}

s8 ExpansionCustomTerrain_GetDefense(const s8 * lookup, int terrainId)
{
    const struct ExpansionCustomTerrainDef * def;

    if (lookup != NULL && (unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return lookup[terrainId];

    def = ExpansionCustomTerrain_GetDef(terrainId);
    if (def == NULL)
        return 0;

    return (lookup == TerrainTable_Def_Fly) ? def->defenseFly : def->defenseCommon;
}

s8 ExpansionCustomTerrain_GetResistance(const s8 * lookup, int terrainId)
{
    const struct ExpansionCustomTerrainDef * def;

    if (lookup != NULL && (unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return lookup[terrainId];

    def = ExpansionCustomTerrain_GetDef(terrainId);
    if (def == NULL)
        return 0;

    return (lookup == TerrainTable_Res_Fly) ? def->resistanceFly : def->resistanceCommon;
}

int ExpansionCustomTerrain_GetHealAmount(int terrainId)
{
    const struct ExpansionCustomTerrainDef * def;

    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return TerrainTable_HealAmount[terrainId];

    def = ExpansionCustomTerrain_GetDef(terrainId);
    return (def != NULL) ? def->healAmount : 0;
}

s8 ExpansionCustomTerrain_GetHealsStatus(int terrainId)
{
    const struct ExpansionCustomTerrainDef * def;

    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return TerrainTable_HealsStatus[terrainId];

    def = ExpansionCustomTerrain_GetDef(terrainId);
    return (def != NULL) ? def->healsStatus : 0;
}

u16 ExpansionCustomTerrain_GetNameMsgId(int terrainId)
{
    const struct ExpansionCustomTerrainDef * def;

    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return gTerrains_0[terrainId];

    def = ExpansionCustomTerrain_GetDef(terrainId);
    if (def == NULL || def->nameMsgId == 0)
        return 0x01C4;

    return def->nameMsgId;
}

u16 ExpansionCustomTerrain_GetBanimFallbackTerrain(u16 terrainId)
{
    const struct ExpansionCustomTerrainDef * def;

    if (terrainId < (u16)TERRAIN_COUNT)
        return terrainId;

    def = ExpansionCustomTerrain_GetDef((int)terrainId);
    if (def == NULL || def->banimFallbackTerrain >= (u8)TERRAIN_COUNT)
        return TERRAIN_NONE;

    return def->banimFallbackTerrain;
}
#else
typedef int ExpansionCustomTerrain_ArchivalEmptyTu;
#endif /* MODERN */
