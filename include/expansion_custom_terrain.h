#ifndef GUARD_EXPANSION_CUSTOM_TERRAIN_H
#define GUARD_EXPANSION_CUSTOM_TERRAIN_H

/*
 * Generic modern-framework custom terrain extension seam (issue #708).
 *
 * Vanilla FE8 defines terrain IDs 0x00..0x40 (TERRAIN_COUNT = 0x41 = 65).
 * In linker/iwram.ld, gWorkingTerrainMoveCosts occupies 0x004BB0..0x004BFF
 * (0x50 = 80 bytes), leaving 15 unused slots (0x41..0x4F) directly inside the
 * existing IWRAM buffer with zero IWRAM/EWRAM shift and zero changes to
 * asm/arm.s's MapFloodCoreStep.
 *
 * This header stays C89/agbcc-safe and leaves include/constants/terrains.h,
 * src/data_terrains.c, generated_data schemas, and the archival agbcc build
 * untouched. Projects define custom terrains by replacing
 * src/data/expansion_custom_terrain_data.c via FE8_PROJECT_CODE_REPLACEMENTS.
 * Default FE8_PROJECT=default ships an all-inactive table (0 custom terrains).
 */

#include "constants/terrains.h"

#define EXPANSION_TERRAIN_CUSTOM_BASE  TERRAIN_COUNT
#define EXPANSION_TERRAIN_CUSTOM_SLOTS 15
#define EXPANSION_TERRAIN_MAX          (EXPANSION_TERRAIN_CUSTOM_BASE + EXPANSION_TERRAIN_CUSTOM_SLOTS)

enum ExpansionCustomTerrainSlot
{
    TERRAIN_CUSTOM_0  = 0x41,
    TERRAIN_CUSTOM_1  = 0x42,
    TERRAIN_CUSTOM_2  = 0x43,
    TERRAIN_CUSTOM_3  = 0x44,
    TERRAIN_CUSTOM_4  = 0x45,
    TERRAIN_CUSTOM_5  = 0x46,
    TERRAIN_CUSTOM_6  = 0x47,
    TERRAIN_CUSTOM_7  = 0x48,
    TERRAIN_CUSTOM_8  = 0x49,
    TERRAIN_CUSTOM_9  = 0x4A,
    TERRAIN_CUSTOM_10 = 0x4B,
    TERRAIN_CUSTOM_11 = 0x4C,
    TERRAIN_CUSTOM_12 = 0x4D,
    TERRAIN_CUSTOM_13 = 0x4E,
    TERRAIN_CUSTOM_14 = 0x4F
};

enum ExpansionTerrainWeather
{
    EXPANSION_TERRAIN_WEATHER_NORMAL = 0,
    EXPANSION_TERRAIN_WEATHER_RAIN   = 1,
    EXPANSION_TERRAIN_WEATHER_SNOW   = 2,
    EXPANSION_TERRAIN_WEATHER_COUNT  = 3
};

enum ExpansionTerrainMoveProfile
{
    EXPANSION_MOVE_PROFILE_COMMON_T2  = 0,
    EXPANSION_MOVE_PROFILE_COMMON_T1  = 1,
    EXPANSION_MOVE_PROFILE_ARMOR      = 2,
    EXPANSION_MOVE_PROFILE_FIGHTER    = 3,
    EXPANSION_MOVE_PROFILE_BERSERKER  = 4,
    EXPANSION_MOVE_PROFILE_BRIGAND    = 5,
    EXPANSION_MOVE_PROFILE_PIRATE     = 6,
    EXPANSION_MOVE_PROFILE_THIEF      = 7,
    EXPANSION_MOVE_PROFILE_MAGIC      = 8,
    EXPANSION_MOVE_PROFILE_CIVILIAN   = 9,
    EXPANSION_MOVE_PROFILE_HORSE_T1   = 10,
    EXPANSION_MOVE_PROFILE_HORSE_T2   = 11,
    EXPANSION_MOVE_PROFILE_ANIMAL_T1  = 12,
    EXPANSION_MOVE_PROFILE_ANIMAL_T2  = 13,
    EXPANSION_MOVE_PROFILE_FLY        = 14,
    EXPANSION_MOVE_PROFILE_DEMON_KING = 15,
    EXPANSION_MOVE_PROFILE_BALLISTA   = 16,
    EXPANSION_MOVE_PROFILE_COUNT      = 17
};

/*
 * Typed descriptor for one custom terrain slot (0x41 + slot).
 * Inactive slots (active == 0) default to impassable (-1), 0 combat/heal
 * bonuses, nameMsgId 0x01C4 ("--"), and banimFallbackTerrain TERRAIN_NONE.
 */
struct ExpansionCustomTerrainDef
{
    /* 00 */ u8 active;
    /* 01 */ u8 banimFallbackTerrain;
    /* 02 */ u16 nameMsgId;
    /* 04 */ s8 avoidCommon;
    /* 05 */ s8 defenseCommon;
    /* 06 */ s8 resistanceCommon;
    /* 07 */ s8 avoidFly;
    /* 08 */ s8 defenseFly;
    /* 09 */ s8 resistanceFly;
    /* 0A */ s8 healAmount;
    /* 0B */ s8 healsStatus;
    /* 0C */ s8 defaultMoveCost;
    /* 0D */ s8 movCost[EXPANSION_TERRAIN_WEATHER_COUNT][EXPANSION_MOVE_PROFILE_COUNT];
};

extern const struct ExpansionCustomTerrainDef
    gExpansionCustomTerrainTable[EXPANSION_TERRAIN_CUSTOM_SLOTS];

#if defined(__GNUC__) && !defined(EXPANSION_CUSTOM_TERRAIN_IMPL)
#define EXPANSION_CUSTOM_TERRAIN_WEAK __attribute__((weak))
#else
#define EXPANSION_CUSTOM_TERRAIN_WEAK
#endif

extern const u8 gExpansionCustomTerrainAnyActive EXPANSION_CUSTOM_TERRAIN_WEAK;

const struct ExpansionCustomTerrainDef * ExpansionCustomTerrain_GetDef(int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
s8 ExpansionCustomTerrain_GetMoveCost(const s8 * mct, int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
void ExpansionCustomTerrain_FillWorkingMoveCosts(const s8 * mct, u8 * workingCosts)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
void ExpansionCustomTerrain_FillWorkingMoveCostsPassableWalls(const s8 * mct, u8 * workingCosts)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
s8 ExpansionCustomTerrain_GetAvoid(const s8 * lookup, int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
s8 ExpansionCustomTerrain_GetDefense(const s8 * lookup, int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
s8 ExpansionCustomTerrain_GetResistance(const s8 * lookup, int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
int ExpansionCustomTerrain_GetHealAmount(int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
s8 ExpansionCustomTerrain_GetHealsStatus(int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
u16 ExpansionCustomTerrain_GetNameMsgId(int terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;
u16 ExpansionCustomTerrain_GetBanimFallbackTerrain(u16 terrainId)
    EXPANSION_CUSTOM_TERRAIN_WEAK;

#undef EXPANSION_CUSTOM_TERRAIN_WEAK

#ifndef EXPANSION_CUSTOM_TERRAIN_IMPL
#if defined(__GNUC__)
#define EXPANSION_CUSTOM_TERRAIN_INLINE static inline __attribute__((always_inline))
#else
#define EXPANSION_CUSTOM_TERRAIN_INLINE static inline
#endif
/*
 * Fast-path inline wrappers for engine call sites under #ifdef MODERN.
 * Vanilla terrain IDs (0..0x40) incur a single unsigned range check and never
 * enter the custom-terrain table; standalone unit tests that compile a single
 * engine translation unit without linking src/expansion_custom_terrain.c also
 * link cleanly via the weak declarations above.
 */
EXPANSION_CUSTOM_TERRAIN_INLINE s8 ExpansionTerrain_GetMoveCost(const s8 * mct, int terrainId)
{
    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return mct[terrainId];

    if (ExpansionCustomTerrain_GetMoveCost != NULL)
        return ExpansionCustomTerrain_GetMoveCost(mct, terrainId);

    return -1;
}

EXPANSION_CUSTOM_TERRAIN_INLINE void ExpansionTerrain_FillWorkingMoveCosts(const s8 * mct, u8 * workingCosts)
{
    if (&gExpansionCustomTerrainAnyActive != NULL && gExpansionCustomTerrainAnyActive == 0)
    {
        if (workingCosts != NULL)
        {
            u8 * p = workingCosts + EXPANSION_TERRAIN_CUSTOM_BASE;

            p[0]  = 0xFF; p[1]  = 0xFF; p[2]  = 0xFF; p[3]  = 0xFF;
            p[4]  = 0xFF; p[5]  = 0xFF; p[6]  = 0xFF; p[7]  = 0xFF;
            p[8]  = 0xFF; p[9]  = 0xFF; p[10] = 0xFF; p[11] = 0xFF;
            p[12] = 0xFF; p[13] = 0xFF; p[14] = 0xFF;
        }
        return;
    }

    if (ExpansionCustomTerrain_FillWorkingMoveCosts != NULL)
    {
        ExpansionCustomTerrain_FillWorkingMoveCosts(mct, workingCosts);
    }
    else if (workingCosts != NULL)
    {
        int i;

        for (i = EXPANSION_TERRAIN_CUSTOM_BASE; i < EXPANSION_TERRAIN_MAX; ++i)
            workingCosts[i] = (u8)-1;
    }
}

EXPANSION_CUSTOM_TERRAIN_INLINE void ExpansionTerrain_FillWorkingMoveCostsPassableWalls(
    const s8 * mct,
    u8 * workingCosts)
{
    if (&gExpansionCustomTerrainAnyActive != NULL && gExpansionCustomTerrainAnyActive == 0)
    {
        if (workingCosts != NULL)
        {
            u8 * p = workingCosts + EXPANSION_TERRAIN_CUSTOM_BASE;

            p[0]  = 1; p[1]  = 1; p[2]  = 1; p[3]  = 1;
            p[4]  = 1; p[5]  = 1; p[6]  = 1; p[7]  = 1;
            p[8]  = 1; p[9]  = 1; p[10] = 1; p[11] = 1;
            p[12] = 1; p[13] = 1; p[14] = 1;
        }
        return;
    }

    if (ExpansionCustomTerrain_FillWorkingMoveCostsPassableWalls != NULL)
    {
        ExpansionCustomTerrain_FillWorkingMoveCostsPassableWalls(mct, workingCosts);
    }
    else if (workingCosts != NULL)
    {
        int i;

        for (i = EXPANSION_TERRAIN_CUSTOM_BASE; i < EXPANSION_TERRAIN_MAX; ++i)
            workingCosts[i] = 1;
    }
}

EXPANSION_CUSTOM_TERRAIN_INLINE s8 ExpansionTerrain_GetAvoid(const s8 * lookup, int terrainId)
{
    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return lookup[terrainId];

    if (ExpansionCustomTerrain_GetAvoid != NULL)
        return ExpansionCustomTerrain_GetAvoid(lookup, terrainId);

    return 0;
}

EXPANSION_CUSTOM_TERRAIN_INLINE s8 ExpansionTerrain_GetDefense(const s8 * lookup, int terrainId)
{
    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return lookup[terrainId];

    if (ExpansionCustomTerrain_GetDefense != NULL)
        return ExpansionCustomTerrain_GetDefense(lookup, terrainId);

    return 0;
}

EXPANSION_CUSTOM_TERRAIN_INLINE s8 ExpansionTerrain_GetResistance(const s8 * lookup, int terrainId)
{
    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return lookup[terrainId];

    if (ExpansionCustomTerrain_GetResistance != NULL)
        return ExpansionCustomTerrain_GetResistance(lookup, terrainId);

    return 0;
}

EXPANSION_CUSTOM_TERRAIN_INLINE int ExpansionTerrain_GetHealAmount(int terrainId)
{
    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return TerrainTable_HealAmount[terrainId];

    if (ExpansionCustomTerrain_GetHealAmount != NULL)
        return ExpansionCustomTerrain_GetHealAmount(terrainId);

    return 0;
}

EXPANSION_CUSTOM_TERRAIN_INLINE s8 ExpansionTerrain_GetHealsStatus(int terrainId)
{
    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return TerrainTable_HealsStatus[terrainId];

    if (ExpansionCustomTerrain_GetHealsStatus != NULL)
        return ExpansionCustomTerrain_GetHealsStatus(terrainId);

    return 0;
}

EXPANSION_CUSTOM_TERRAIN_INLINE u16 ExpansionTerrain_GetNameMsgId(int terrainId)
{
    if ((unsigned)terrainId < (unsigned)TERRAIN_COUNT)
        return gTerrains_0[terrainId];

    if (ExpansionCustomTerrain_GetNameMsgId != NULL)
        return ExpansionCustomTerrain_GetNameMsgId(terrainId);

    return 0x01C4;
}

EXPANSION_CUSTOM_TERRAIN_INLINE u16 ExpansionTerrain_GetBanimFallbackTerrain(u16 terrainId)
{
    if (terrainId < (u16)TERRAIN_COUNT)
        return terrainId;

    if (ExpansionCustomTerrain_GetBanimFallbackTerrain != NULL)
        return ExpansionCustomTerrain_GetBanimFallbackTerrain(terrainId);

    return TERRAIN_NONE;
}
#endif /* !EXPANSION_CUSTOM_TERRAIN_IMPL */

#endif /* GUARD_EXPANSION_CUSTOM_TERRAIN_H */
