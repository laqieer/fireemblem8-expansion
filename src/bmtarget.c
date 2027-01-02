#include "global.h"

#ifndef FE8_ARCHIVAL_BUILD
#include "bmtarget.h"
#endif
#if FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
#include "action_semantics.h"
#endif
#include "bmmap.h"
#include "bmunit.h"
#include "uiselecttarget.h"
#include "bmidoten.h"
#include "bmtrick.h"
#include "bmphase.h"
#include "bmitem.h"
#include "bmreliance.h"
#include "bmarch.h"
#include "rng.h"
#include "bmsave.h"
#include "eventinfo.h"

#include "constants/classes.h"
#ifndef FE8_ARCHIVAL_BUILD
#include "constants/items.h"
#endif
#ifdef MODERN
#include "expansion_custom_terrain.h"
#endif
#include "constants/terrains.h"

struct Unit* EWRAM_DATA gSubjectUnit = NULL;

s8 CanUnitCrossTerrain(struct Unit* unit, int terrain);
#ifndef FE8_ARCHIVAL_BUILD
static bool IsObstacleTargetAt(int x, int y);
#endif

void ForEachUnitInMovement(void(*func)(struct Unit* unit)) {
    int ix;
    int iy;

    for (iy = gBmMapSize.y - 1; iy >= 0; iy--) {
        for (ix = gBmMapSize.x - 1; ix >= 0; ix--) {

            if (gMapMovementSigned[iy][ix] == 0) {
                continue;
            }

            if (gBmMapUnit[iy][ix] == 0) {
                continue;
            }

            func(GetUnit(gBmMapUnit[iy][ix]));
        }
    }

    return;
}

void ForEachUnitInRange(void(*func)(struct Unit* unit)) {
    int ix;
    int iy;

    for (iy = gBmMapSize.y - 1; iy >= 0; iy--) {
        for (ix = gBmMapSize.x - 1; ix >= 0; ix--) {

            if (gMapRangeSigned[iy][ix] == 0) {
                continue;
            }

            if (gBmMapUnit[iy][ix] == 0) {
                continue;
            }

            func(GetUnit(gBmMapUnit[iy][ix]));
        }
    }

    return;
}

void ForEachPosInRange(void(*func)(int x, int y)) {
    int ix;
    int iy;

    for (iy = gBmMapSize.y - 1; iy >= 0; iy--) {
        for (ix = gBmMapSize.x - 1; ix >= 0; ix--) {

            if (gMapRangeSigned[iy][ix] == 0) {
                continue;
            }

            func(ix, iy);
        }
    }

    return;
}

void ForEachAdjacentUnit(int x, int y, void(*func)(struct Unit* unit)) {
    InitTargets(x, y);

    MapAddInRange(x, y, 1, 1);
    MapAddInRange(x, y, 0, -1);

    ForEachUnitInRange(func);

    return;
}

void ForEachAdjacentPosition(int x, int y, void(*func)(int x, int y)) {
    InitTargets(x, y);

    MapAddInRange(x, y, 1, 1);
    MapAddInRange(x, y, 0, -1);

    ForEachPosInRange(func);

    return;
}

void ForEachPosAtSinglePosition(int x, int y, void(*func)(int x, int y)) {
    s8 ix;
    s8 iy;

    InitTargets(x, y);

    for (iy = -1; iy < 2; iy++) {
        for (ix = -1; ix < 2; ix++) {
            if ((x >= 0) && (y >= 0)) {
                gWorkingBmMap[y][x]++;
            }
        }
    }

    ForEachPosInRange(func);

    return;
}

void ForEachPosIn12Range(int x, int y, void(*func)(int x, int y)) {
    InitTargets(x, y);

    MapAddInRange(x, y, 2, 1);
    MapAddInRange(x, y, 0, -1);

    ForEachPosInRange(func);

    return;
}

void ForEachUnitInMagBy2Range(void(*func)(struct Unit* unit)) {
    int x = gSubjectUnit->xPos;
    int y = gSubjectUnit->yPos;

    InitTargets(x, y);

    MapAddInRange(x, y, GetUnitMagBy2Range(gSubjectUnit), 1);
    MapAddInRange(x, y, 0, -1);

    ForEachUnitInRange(func);

    return;
}

void TryAddTrapsToTargetList(void) {
    struct Trap* trap;

    for (trap = GetTrap(0); trap->type != TRAP_NONE; ++trap) {
        if (trap->type != TRAP_OBSTACLE) {
            continue;
        }

#ifdef FE8_ARCHIVAL_BUILD
        if ((gBmMapTerrain[trap->yPos][trap->xPos] == TERRAIN_WALL_DAMAGED) && (gMapRangeSigned[trap->yPos][trap->xPos] != 0)) {
            AddTarget(trap->xPos, trap->yPos, 0, trap->extra);
        }

        if ((gBmMapTerrain[trap->yPos + 1][trap->xPos] == TERRAIN_WALL_DAMAGED) && (gMapRangeSigned[trap->yPos + 1][trap->xPos] != 0)) {
            AddTarget(trap->xPos, trap->yPos + 1, 0, trap->extra);
        }

        if ((gBmMapTerrain[trap->yPos][trap->xPos] == TERRAIN_SNAG) && (gMapRangeSigned[trap->yPos][trap->xPos] != 0)) {
            AddTarget(trap->xPos, trap->yPos, 0, trap->extra);
        }
#else
        if (IsObstacleTargetAt(trap->xPos, trap->yPos)
            && gMapRangeSigned[trap->yPos][trap->xPos] != 0)
            AddTarget(trap->xPos, trap->yPos, 0, trap->extra);
        if (trap->yPos + 1 < gBmMapSize.y
            && IsObstacleTargetAt(trap->xPos, trap->yPos + 1)
            && gMapRangeSigned[trap->yPos + 1][trap->xPos] != 0)
            AddTarget(trap->xPos, trap->yPos + 1, 0, trap->extra);
#endif
    }

    return;
}

#ifndef FE8_ARCHIVAL_BUILD
struct Trap* GetObstacleTrapForTarget(int x, int y)
{
    struct Trap* trap;

    for (trap = GetTrap(0); trap->type != TRAP_NONE; ++trap)
        if (trap->xPos == x && trap->yPos == y)
            return trap->type == TRAP_OBSTACLE ? trap : NULL;
    if (y <= 0
        || gBmMapTerrain[y][x] != TERRAIN_WALL_DAMAGED
        || gBmMapTerrain[y - 1][x] != TERRAIN_WALL_DAMAGED)
        return NULL;
    for (trap = GetTrap(0); trap->type != TRAP_NONE; ++trap)
        if (trap->xPos == x && trap->yPos == y - 1)
            return trap->type == TRAP_OBSTACLE ? trap : NULL;
    return NULL;
}

bool IsSnagObstacleTarget(int x, int y)
{
    struct Trap* trap;

    if (x < 0 || x >= gBmMapSize.x
        || y < 0 || y >= gBmMapSize.y
        || gBmMapTerrain[y][x] != TERRAIN_SNAG)
        return false;
    trap = GetTrapAt(x, y);
    return trap != NULL && trap->type == TRAP_OBSTACLE;
}

static bool IsObstacleTargetAt(int x, int y)
{
    if (x < 0 || x >= gBmMapSize.x
        || y < 0 || y >= gBmMapSize.y)
        return false;
    return gBmMapUnit[y][x] == 0 && GetObstacleTrapForTarget(x, y) != NULL
        && (gBmMapTerrain[y][x] == TERRAIN_SNAG
            || gBmMapTerrain[y][x] == TERRAIN_WALL_DAMAGED);
}

bool IsSnagAttackTargetAt(
    int item,
    int x,
    int y,
    int targetX,
    int targetY)
{
    int distance;

    if (!IsSnagObstacleTarget(targetX, targetY))
        return false;
    distance = ABS(x - targetX) + ABS(y - targetY);
    return distance >= GetItemMinRange(item)
        && distance <= GetItemMaxRange(item);
}

bool IsObstacleAttackTargetAt(
    int item,
    int x,
    int y,
    int targetX,
    int targetY)
{
    int distance;

    if (!IsObstacleTargetAt(targetX, targetY))
        return false;
    distance = ABS(x - targetX) + ABS(y - targetY);
    return distance >= GetItemMinRange(item)
        && distance <= GetItemMaxRange(item);
}
#endif

void AddUnitToTargetListIfNotAllied(struct Unit* unit) {

    if (!AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        AddTarget(unit->xPos, unit->yPos, unit->index, 0);
    }

    return;
}

void MakeTargetListForWeapon(struct Unit* unit, int item) {

    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    InitTargets(x, y);

    BmMapFill(gBmMapRange, 0);

    MapAddInBoundedRange(x, y, GetItemMinRange(item), GetItemMaxRange(item));

    ForEachUnitInRange(AddUnitToTargetListIfNotAllied);

    TryAddTrapsToTargetList();

    return;
}

void TryAddUnitToTradeTargetList(struct Unit* unit) {

    if (!IsSameAllegiance(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (gSubjectUnit->pClassData->number == CLASS_PHANTOM || unit->pClassData->number == CLASS_PHANTOM) {
        return;
    }

    if (unit->statusIndex != UNIT_STATUS_BERSERK) {

        if (gSubjectUnit->items[0] != 0 || unit->items[0] != 0) {

            if (!(UNIT_CATTRIBUTES(unit) & CA_SUPPLY)) {
                AddTarget(unit->xPos, unit->yPos, unit->index, 0);
            }
        }
    }

    if (unit->state & US_RESCUING) {
        struct Unit* rescue = GetUnit(unit->rescue);

        if (UNIT_FACTION(rescue) != FACTION_BLUE) {
            return;
        }

        if (gSubjectUnit->items[0] == 0 && rescue->items[0] == 0 ) {
            return;
        }

        AddTarget(unit->xPos, unit->yPos, rescue->index, 0);
    }

    return;
}

void MakeTradeTargetList(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);
    ForEachAdjacentUnit(x, y, TryAddUnitToTradeTargetList);

    if (gSubjectUnit->state & US_RESCUING) {
        int count = GetSelectTargetCount();
        TryAddUnitToTradeTargetList(GetUnit(gSubjectUnit->rescue));

        if (count != GetSelectTargetCount()) {
            GetTarget(count)->x = gSubjectUnit->xPos;
            GetTarget(count)->y = gSubjectUnit->yPos;
        }
    }

    return;
}

void TryAddUnitToRescueTargetList(struct Unit* unit) {

    if (!AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (gSubjectUnit->pClassData->number == CLASS_PHANTOM || unit->pClassData->number == CLASS_PHANTOM) {
        return;
    }

    if (unit->statusIndex == UNIT_STATUS_BERSERK) {
        return;
    }

    if (unit->state & (US_RESCUING | US_RESCUED)) {
        return;
    }

    if (!CanUnitRescue(gSubjectUnit, unit)) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeRescueTargetList(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToRescueTargetList);

    return;
}

void TryAddToDropTargetList(int x, int y) {

    if (gBmMapUnit[y][x] != 0) {
        return;
    }

    if (!CanUnitCrossTerrain(GetUnit(gSubjectUnit->rescue), gBmMapTerrain[y][x])) {
        return;
    }

    AddTarget(x, y, 0, 0);

    return;
}

void MakeDropTargetList(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentPosition(x, y, TryAddToDropTargetList);
    return;
}

void TryAddRescuedUnitToTakeTargetList(struct Unit* unit) {

    if (!IsSameAllegiance(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (!(unit->state & US_RESCUING)) {
        return;
    }

    if (UNIT_CATTRIBUTES(unit) & CA_SUPPLY) {
        return;
    }

    if (!CanUnitRescue(gSubjectUnit, GetUnit(unit->rescue))) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTakeTargetList(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddRescuedUnitToTakeTargetList);

    return;
}

void TryAddUnitToGiveTargetList(struct Unit* unit) {

    if (!IsSameAllegiance(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (unit->state & US_RESCUING) {
        return;
    }

    if (unit->statusIndex == UNIT_STATUS_BERSERK || unit->statusIndex == UNIT_STATUS_SLEEP) {
        return;
    }

    if (UNIT_CATTRIBUTES(unit) & CA_SUPPLY) {
        return;
    }

    if (!CanUnitRescue(unit, GetUnit(gSubjectUnit->rescue))) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeGiveTargetList(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToGiveTargetList);

    return;
}

void TryAddUnitToTalkTargetList(struct Unit* unit) {
    if (unit->statusIndex == UNIT_STATUS_BERSERK || unit->statusIndex == UNIT_STATUS_SLEEP) {
        return;
    }

    if (!CheckForCharacterEvents(gSubjectUnit->pCharacterData->number, unit->pCharacterData->number)) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, unit->pCharacterData->number);

    return;
}

void MakeTalkTargetList(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToTalkTargetList);

    return;
}

void MakeTargetListForSupport(struct Unit* unit) {
    int i;
    int count;

    gSubjectUnit = unit;

    InitTargets(unit->xPos, unit->yPos);

    count = GetUnitSupporterCount(gSubjectUnit);

    for (i = 0; i < count; i++) {

        struct Unit* other = GetUnitSupporterUnit(gSubjectUnit, i);

        if (other == 0) {
            continue;
        }

        if (RECT_DISTANCE(gSubjectUnit->xPos, gSubjectUnit->yPos, other->xPos, other->yPos) != 1) {
            continue;
        }

        if (!CanUnitSupportNow(gSubjectUnit, i)) {
            continue;
        }

        if (other->state & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED | US_BIT16)) {
            continue;
        }

        if (other->statusIndex == UNIT_STATUS_BERSERK || other->statusIndex == UNIT_STATUS_SLEEP) {
            continue;
        }

        AddTarget(other->xPos, other->yPos, other->index, i);
    }

    return;
}

void AddUnitToTargetListIfAllied(struct Unit* unit) {
    if (AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 1);

    return;
}

void FillBallistaRangeMaybe(struct Unit* unit) {

    int unk;

    int x = unit->xPos;
    int y = unit->yPos;
    gSubjectUnit = unit;

    InitTargets(x, y);

    unk = GetSomeBallistaItemAt(x, y);
    if (unk != 0) {
        BmMapFill(gBmMapRange, 0);

        MapAddInBoundedRange(x, y, GetItemMinRange(unk), GetItemMaxRange(unk));

        ForEachUnitInRange(AddUnitToTargetListIfAllied);

        TryAddTrapsToTargetList();
    }

    return;
}

void TryAddClosedDoorToTargetList(int x, int y) {

#if FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
    if (!ActionSemantics_IsUnlockStaffTarget(
            gSubjectUnit,
            gSubjectUnit->xPos,
            gSubjectUnit->yPos,
            x,
            y)) {
        return;
    }
#else
    if (gBmMapTerrain[y][x] != TERRAIN_DOOR) {
        return;
    }

    if (!IsThereClosedDoorAt(x, y)) {
        return;
    }
#endif

    AddTarget(x, y, TERRAIN_DOOR, 0);

    return;
}

void TryAddBridgeToTargetList(int x, int y) {

    if (gBmMapTerrain[y][x] != TERRAIN_BRIDGE_14) {
        return;
    }

    if (!IsThereClosedDoorAt(x, y)) {
        return;
    }

    AddTarget(x, y, TERRAIN_BRIDGE_14, 0);

    return;
}

void MakeTargetListForDoorAndBridges(struct Unit* unit, int terrainId) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    switch (terrainId) {
        case TERRAIN_DOOR:
            ForEachAdjacentPosition(x, y, TryAddClosedDoorToTargetList);
            return;
        case TERRAIN_BRIDGE_14:
            ForEachAdjacentPosition(x, y, TryAddBridgeToTargetList);
            return;
    }

    return;
}

void TryAddDoorOrBridgeToTargetList(int x, int y) {
#if FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
    if (!ActionSemantics_IsPickTarget(
            gSubjectUnit->xPos,
            gSubjectUnit->yPos,
            x,
            y)) {
        return;
    }
#endif
    switch (gBmMapTerrain[y][x]) {
        case TERRAIN_DOOR:
            AddTarget(x, y, TERRAIN_DOOR, 0);
            return;
        case TERRAIN_BRIDGE_14:
            AddTarget(x, y, TERRAIN_BRIDGE_14, 0);
            return;
    }

    return;
}

void MakeTargetListForPick(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentPosition(x, y, TryAddDoorOrBridgeToTargetList);

#if FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
    if (ActionSemantics_IsPickTarget(x, y, x, y)) {
#else
    if (gBmMapTerrain[unit->yPos][unit->xPos] == TERRAIN_CHEST_FULL) {
#endif
        AddTarget(x, y, TERRAIN_CHEST_FULL, 0);
    }

    return;
}

void MakeTerrainHealTargetList(int faction) {
    int i;

    InitTargets(0, 0);

    for (i = faction + 1; i < faction + 0x40; i++) {
        struct Unit* unit = GetUnit(i);
        int terrainId;
        int amount;

        if (!UNIT_IS_VALID(unit)) {
            continue;
        }

        if (unit->state & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED | US_BIT16)) {
            continue;
        }

        terrainId = gBmMapTerrain[unit->yPos][unit->xPos];

        if (GetTerrainHealAmount(terrainId) != 0 && (GetUnitCurrentHp(unit) != GetUnitMaxHp(unit))) {
            amount = (GetTerrainHealAmount(terrainId) * GetUnitMaxHp(unit)) / 100;
            AddTarget(unit->xPos, unit->yPos, unit->index, amount);
        }

        if (GetTerrainHealsStatus(terrainId) == 0) {
            continue;
        }

        if (unit->statusIndex == UNIT_STATUS_NONE) {
            continue;
        }

        if (unit->statusIndex == UNIT_STATUS_13) {
            unit->statusIndex = UNIT_STATUS_PETRIFY;
        }

        AddTarget(unit->xPos, unit->yPos, unit->index, -1);
    }

    return;
}

void MakePoisonDamageTargetList(int faction) {

    int i;

    InitTargets(0, 0);

    for (i = faction + 1; i < faction + 0x40; i++) {
        struct Unit* unit = GetUnit(i);

        if (!UNIT_IS_VALID(unit)) {
            continue;
        }

        if (unit->state & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED | US_BIT16)) {
            continue;
        }

        if (unit->statusIndex != UNIT_STATUS_POISON) {
            continue;
        }

        AddTarget(unit->xPos, unit->yPos, unit->index, NextRN_N(3) + 1);
    }

    return;
}

//! FE8U = 0x08025A64
void MakeGorgonEggHatchTargetList(int faction)
{
    int i;
    s8 damage;

    InitTargets(0, 0);

    // Amount that the Gorgon Egg "heals" per turn
    damage = 5;

    for (i = faction + 1; i < faction + 0x40; i++)
    {
        struct Unit * unit = GetUnit(i);
        struct Trap * trap;
        int delay;

        if (!UNIT_IS_VALID(unit))
        {
            continue;
        }

        if (unit->state & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED | US_BIT16))
        {
            continue;
        }

        if (unit->statusIndex != UNIT_STATUS_RECOVER)
        {
            continue;
        }

        trap = GetTypedTrapAt(unit->xPos, unit->yPos, TRAP_GORGON_EGG);

        if (trap == NULL)
        {
            continue;
        }

        // If the egg was assigned a "delay", count down this value first.
        // The egg does not start healing until the "delay" is 0.

        delay = (u8)trap->data[TRAP_EXTDATA_TRAP_TURNFIRST] - 1;

        if (delay > 0)
        {
            trap->data[TRAP_EXTDATA_TRAP_TURNFIRST] = delay;
            trap->data[TRAP_EXTDATA_TRAP_COUNTER] = trap->data[TRAP_EXTDATA_TRAP_TURNNEXT];

            continue;
        }

        trap->data[TRAP_EXTDATA_TRAP_TURNFIRST] = 0;

        trap->data[TRAP_EXTDATA_TRAP_COUNTER]++;

        // Only heal the egg if the turn counter is greater than the interval.
        // In vanilla FE8, the interval is hard-coded to 1 (i.e. the egg heals every turn).

        if (trap->data[TRAP_EXTDATA_TRAP_COUNTER] < trap->data[TRAP_EXTDATA_TRAP_TURNNEXT])
        {
            continue;
        }

        trap->data[TRAP_EXTDATA_TRAP_COUNTER] = 0;
        AddTarget(unit->xPos, unit->yPos, unit->index, damage);
    }

    return;
}

void TryAddUnitToRefreshTargetList(struct Unit* unit) {

    if (!IsSameAllegiance(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (!(unit->state & US_UNSELECTABLE)) {
        return;
    }

    if (unit->statusIndex == UNIT_STATUS_PETRIFY || unit->statusIndex == UNIT_STATUS_13) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForRefresh(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToRefreshTargetList);

    return;
}

void AddAsTarget_IfCanStealFrom(struct Unit* unit) {
    int i;

    if (UNIT_FACTION(unit) != FACTION_RED) {
        return;
    }

    if (gActiveUnit->spd < unit->spd) {
        return;
    }

    for (i = 0; i < UNIT_ITEM_COUNT; i++) {
        u16 item = unit->items[i];

        if (item == 0) {
            return;
        }

        if (!IsItemStealable(item)) {
            continue;
        }

        AddTarget(unit->xPos, unit->yPos, unit->index, 0);
        return;
    }

    return;
}

void MakeTargetListForSteal(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, AddAsTarget_IfCanStealFrom);

    return;
}

void AddAsTarget_IfPositionCleanForSummon(int x, int y) {

#if FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
    if (!ActionSemantics_IsNormalSummonTarget(
            gSubjectUnit,
            gSubjectUnit->xPos,
            gSubjectUnit->yPos,
            x,
            y)) {
        return;
    }
#else
    if (gBmMapUnit[y][x] != 0) {
        return;
    }

    if (gPlaySt.chapterVisionRange != 0 && gBmMapFog[y][x] == 0) {
        return;
    }

    if (!CanUnitCrossTerrain(gSubjectUnit, gBmMapTerrain[y][x])) {
        return;
    }
#endif

    AddTarget(x, y, 0, 0);

    return;
}

void MakeTargetListForSummon(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentPosition(x, y, AddAsTarget_IfPositionCleanForSummon);

    return;
}

void AddPosToTargetListIfCleanForSummon(int x, int y) {

    if (gBmMapUnit[y][x] != 0) {
        return;
    }

    if (gPlaySt.chapterVisionRange != 0 && gBmMapFog[y][x] == 0) {
        return;
    }

    if (!CanUnitCrossTerrain(gSubjectUnit, gBmMapTerrain[y][x])) {
        return;
    }

    AddTarget(x, y, 0, 0);

    return;
}

void MakeSummonTargetListSouth(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachPosAtSinglePosition(x, y + 4, AddPosToTargetListIfCleanForSummon);

    return;
}

void MakeSummonTargetListWest(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachPosAtSinglePosition(x - 4, y, AddPosToTargetListIfCleanForSummon);

    return;
}

void MakeSummonTargetListEast(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachPosAtSinglePosition(x + 4, y, AddPosToTargetListIfCleanForSummon);

    return;
}

void MakeSummonTargetListNorth(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachPosAtSinglePosition(x, y - 4, AddPosToTargetListIfCleanForSummon);

    return;
}

#ifndef FE8_ARCHIVAL_BUILD
bool IsUnitInHealTargetList(
    const struct Unit* subject,
    const struct Unit* unit)
{
    return UNIT_IS_VALID(unit)
        && AreUnitsAllied(subject->index, unit->index)
        && !(unit->state & US_RESCUED)
        && GetUnitCurrentHp((struct Unit*)unit)
            < GetUnitMaxHp((struct Unit*)unit);
}
#endif

void TryAddUnitToHealTargetList(struct Unit* unit) {
#ifdef FE8_ARCHIVAL_BUILD
    if (!AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (unit->state & US_RESCUED) {
        return;
    }

    if (GetUnitCurrentHp(unit) == GetUnitMaxHp(unit)) {
        return;
    }
#else
    if (!IsUnitInHealTargetList(gSubjectUnit, unit))
        return;
#endif

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

#ifndef FE8_ARCHIVAL_BUILD
bool HasRangedHealTargetAt(
    const struct Unit* subject,
    int x,
    int y)
{
    int unitId;
    int range = GetUnitMagBy2Range((struct Unit*)subject);

    for (unitId = 1; unitId < 0xC0; unitId++)
    {
        struct Unit* unit = GetUnit(unitId);
        int distance;

        if (unit == subject
            || !IsUnitInHealTargetList(subject, unit)
            || (unit->state & (US_UNAVAILABLE | US_HIDDEN)))
            continue;
        distance = ABS(x - unit->xPos) + ABS(y - unit->yPos);
        if (distance >= 1 && distance <= range)
            return true;
    }
    return false;
}
#endif

void MakeTargetListForAdjacentHeal(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToHealTargetList);

    return;
}

void MakeTargetListForRangedHeal(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    InitTargets(x, y);

    BmMapFill(gBmMapRange, 0);

    MapAddInRange(x, y, GetUnitMagBy2Range(gSubjectUnit), 1);

    ForEachUnitInRange(TryAddUnitToHealTargetList);

    return;
}

void AddToTargetListIfNotAllied(struct Unit* unit) {

    if (AreUnitsAllied(gSubjectUnit->index, unit->index) == 1) {
        return;
    }

    if (unit->statusIndex != UNIT_STATUS_NONE) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForFuckingNightmare(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    InitTargets(x, y);

    BmMapFill(gBmMapRange, 0);

    MapAddInRange(x, y, 3, 1);
    MapAddInRange(x, y, 0, -1);

    ForEachUnitInRange(AddToTargetListIfNotAllied);

    return;
}

void TryAddUnitToRestoreTargetList(struct Unit* unit) {

    if (!AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (unit->state & US_RESCUED) {
        return;
    }

    if (unit->statusIndex == UNIT_STATUS_NONE) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForRestore(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToRestoreTargetList);

    return;
}

void TryAddUnitToBarrierTargetList(struct Unit* unit) {

    if (!AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (unit->state & US_RESCUED) {
        return;
    }

    if (unit->barrierDuration >= 7) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForBarrier(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToBarrierTargetList);

    return;
}

void TryAddUnitToRescueStaffTargetList(struct Unit* unit) {

    if (!AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForRescueStaff(struct Unit* unit) {
    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachUnitInMagBy2Range(TryAddUnitToRescueStaffTargetList);

    return;
}

void TryAddUnitToSilenceTargetList(struct Unit* unit) {

    if (AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (unit->statusIndex != UNIT_STATUS_NONE && unit->statusIndex != UNIT_STATUS_SILENCED) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void TryAddUnitToSleepTargetList(struct Unit* unit) {

    if (AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (unit->statusIndex != UNIT_STATUS_NONE && unit->statusIndex != UNIT_STATUS_SLEEP) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void TryAddUnitToBerserkTargetList(struct Unit* unit) {

    if (AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    if (unit->statusIndex != UNIT_STATUS_NONE && unit->statusIndex != UNIT_STATUS_BERSERK) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForSilence(struct Unit* unit) {
    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachUnitInMagBy2Range(TryAddUnitToSilenceTargetList);

    return;
}

void MakeTargetListForSleep(struct Unit* unit) {
    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachUnitInMagBy2Range(TryAddUnitToSleepTargetList);

    return;
}

void MakeTargetListForBerserk(struct Unit* unit) {
    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachUnitInMagBy2Range(TryAddUnitToBerserkTargetList);

    return;
}

void TryAddUnitToWarpTargetList(struct Unit* unit) {
    if (!AreUnitsAllied(gSubjectUnit->index, unit->index)) {
        return;
    }

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForWarp(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToWarpTargetList);

    return;
}

void MakeTargetListForUnlock(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachPosIn12Range(x, y, TryAddClosedDoorToTargetList);

    return;
}

#ifndef FE8_ARCHIVAL_BUILD
bool IsUnitInHammerneTargetList(
    const struct Unit* subject,
    const struct Unit* unit)
{
    int i;

    if (!UNIT_IS_VALID(unit)
        || !IsSameAllegiance(subject->index, unit->index))
        return false;

    for (i = 0; i < UNIT_ITEM_COUNT; i++) {
        if (IsItemHammernable(unit->items[i]))
            return true;
    }

    return false;
}
#endif

void TryAddUnitToHammerneTargetList(struct Unit* unit) {
#ifdef FE8_ARCHIVAL_BUILD
    int i;

    if (!IsSameAllegiance(gSubjectUnit->index, unit->index)) {
        return;
    }

    for (i = 0; i < UNIT_ITEM_COUNT; i++) {
        if (IsItemHammernable(unit->items[i])) {
            AddTarget(unit->xPos, unit->yPos, unit->index, 0);
            break;
        }
    }
#else
    if (!IsUnitInHammerneTargetList(gSubjectUnit, unit))
        return;

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);
#endif
}

void MakeTargetListForHammerne(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToHammerneTargetList);

    return;
}

void MakeTargetListForLatona(struct Unit* unit) {
    int phase;
    int i;

    InitTargets(unit->xPos, unit->yPos);

    phase = GetCurrentPhase();

    for (i = phase + 1; i < phase + 0x80; i++) {
        struct Unit* other = GetUnit(i);

#ifdef FE8_ARCHIVAL_BUILD
        if (!UNIT_IS_VALID(other)) {
            continue;
        }

        if (other->state & US_UNAVAILABLE) {
            continue;
        }

        if ((GetUnitCurrentHp(other) == GetUnitMaxHp(other)) && (other->statusIndex == UNIT_STATUS_NONE)) {
            continue;
        }

        if (other == unit) {
            continue;
        }
#else
        if (!IsUnitInLatonaTargetList(unit, other))
            continue;
#endif

        AddTarget(other->xPos, other->yPos, other->index, 0);
    }

    return;
}

#ifndef FE8_ARCHIVAL_BUILD
bool IsUnitInLatonaTargetList(
    const struct Unit* subject,
    const struct Unit* unit)
{
    return UNIT_IS_VALID(unit)
        && !(unit->state & US_UNAVAILABLE)
        && unit != subject
        && (GetUnitCurrentHp((struct Unit*)unit)
                < GetUnitMaxHp((struct Unit*)unit)
            || unit->statusIndex != UNIT_STATUS_NONE);
}

bool HasLatonaTarget(const struct Unit* subject)
{
    int phase = GetCurrentPhase();
    int unitId;

    for (unitId = phase + 1; unitId < phase + 0x80; unitId++)
    {
        struct Unit* unit = GetUnit(unitId);

        if (IsUnitInLatonaTargetList(subject, unit))
            return true;
    }
    return false;
}

bool IsUnitInStaffTargetListAt(
    struct Unit* subject,
    struct Unit* unit,
    int item,
    int x,
    int y)
{
    int itemId = GetItemIndex(item);
    int range = GetItemMaxRange(item);
    int distance;
    bool allied;

    if (!UNIT_IS_VALID(unit) || unit == subject)
        return false;
    distance = ABS(x - unit->xPos) + ABS(y - unit->yPos);
    if (range == 0)
        range = GetUnitMagBy2Range(subject);
    if (distance < GetItemMinRange(item) || distance > range)
        return false;
    allied = AreUnitsAllied(subject->index, unit->index);

    switch (itemId)
    {
    case ITEM_STAFF_HEAL:
    case ITEM_STAFF_MEND:
    case ITEM_STAFF_RECOVER:
    case ITEM_STAFF_PHYSIC:
        return IsUnitInHealTargetList(subject, unit);

    case ITEM_STAFF_RESTORE:
        return allied && unit->statusIndex != UNIT_STATUS_NONE;

    case ITEM_STAFF_RESCUE:
    case ITEM_STAFF_WARP:
        return allied;

    case ITEM_STAFF_REPAIR:
        return IsUnitInHammerneTargetList(subject, unit);

    case ITEM_STAFF_BARRIER:
        return allied && unit->barrierDuration < 7;

    case ITEM_STAFF_SILENCE:
        return !allied
            && (unit->statusIndex == UNIT_STATUS_NONE
                || unit->statusIndex == UNIT_STATUS_SILENCED);

    case ITEM_STAFF_SLEEP:
        return !allied
            && (unit->statusIndex == UNIT_STATUS_NONE
                || unit->statusIndex == UNIT_STATUS_SLEEP);

    case ITEM_STAFF_BERSERK:
        return !allied
            && (unit->statusIndex == UNIT_STATUS_NONE
                || unit->statusIndex == UNIT_STATUS_BERSERK);

    default:
        return false;
    }
}
#endif

void PidStatsRecordTargetListDeaths(int unk) {
    int i;
    int count = GetSelectTargetCount();

    for (i = 0; i < count; i++) {
        struct SelectTarget* target = GetTarget(i);

        struct Unit* unit = GetUnit(target->uid);

        if (GetUnitCurrentHp(unit) <= target->extra) {
            PidStatsRecordDefeatInfo(unit->pCharacterData->number, 0, unk);
            PidStatsRecordLoseData(unit->pCharacterData->number);
        }
    }

    return;
}

void TryAddToMineTargetList(int x, int y) {
#if !defined(FE8_ARCHIVAL_BUILD) \
    && FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
    if (!ActionSemantics_IsTargetedItemTarget(
            gSubjectUnit, NULL, ITEM_MINE,
            gSubjectUnit->xPos, gSubjectUnit->yPos, x, y))
        return;
#else
    struct Trap* trap;

    if (gBmMapUnit[y][x] != 0) {
        return;
    }

    if ((gPlaySt.chapterVisionRange != 0) && (gBmMapFog[y][x] == 0)) {
        return;
    }

    if (!CanUnitCrossTerrain(gSubjectUnit, gBmMapTerrain[y][x])) {
        return;
    }

    trap = GetTrapAt(x, y);

    if ((trap != 0) && (trap->type != TRAP_TORCHLIGHT)) {
        return;
    }
#endif

    AddTarget(x, y, 0, 0);

    return;
}

void MakeTargetListForMine(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);
    ForEachAdjacentPosition(x, y, TryAddToMineTargetList);

    return;
}

void TryAddToLightRuneTargetList(int x, int y) {
#if !defined(FE8_ARCHIVAL_BUILD) \
    && FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
    if (!ActionSemantics_IsTargetedItemTarget(
            gSubjectUnit, NULL, ITEM_LIGHTRUNE,
            gSubjectUnit->xPos, gSubjectUnit->yPos, x, y))
        return;
#else
    struct Trap* trap;

    if (gBmMapUnit[y][x] != 0) {
        return;
    }

    trap = GetTrapAt(x, y);

    if (trap != 0) {
        return;
    }

#ifdef MODERN
    if (ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_FlyNormal, gBmMapTerrain[y][x]) <= 0) {
#else
    if (TerrainTable_MovCost_FlyNormal[gBmMapTerrain[y][x]] <= 0) {
#endif
        return;
    }
#endif

    AddTarget(x, y, 0, 0);

    return;
}

void MakeTargetListForLightRune(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentPosition(x, y, TryAddToLightRuneTargetList);

    return;
}

void TryAddUnitToDanceRingTargetList(struct Unit* unit) {
#if !defined(FE8_ARCHIVAL_BUILD) \
    && FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
    if (!ActionSemantics_IsTargetedItemTarget(
            gSubjectUnit, unit, ITEM_FILLAS_MIGHT,
            gSubjectUnit->xPos, gSubjectUnit->yPos,
            unit->xPos, unit->yPos))
        return;
#else
    if (UNIT_FACTION(unit) != FACTION_BLUE) {
        return;
    }

    if (unit->statusIndex != UNIT_STATUS_NONE) {
        return;
    }
#endif

    AddTarget(unit->xPos, unit->yPos, unit->index, 0);

    return;
}

void MakeTargetListForDanceRing(struct Unit* unit) {
    int x = unit->xPos;
    int y = unit->yPos;

    gSubjectUnit = unit;

    BmMapFill(gBmMapRange, 0);

    ForEachAdjacentUnit(x, y, TryAddUnitToDanceRingTargetList);

    return;
}