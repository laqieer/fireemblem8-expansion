#include "global.h"

#define AiTryExecScriptB GradoNative_AiTryExecScriptB
#include "../../../src/cp_script.c"
#undef AiTryExecScriptB

#include "../include/grado_roster.h"

enum GradoEscortMode {
    GRADO_ESCORT_MODE_ESCAPE_ZONE = 0,
    GRADO_ESCORT_MODE_ARRIVE_STAY = 1,
};

struct GradoEscortGoalSpec {
    u8 chapterIndex;
    u8 charId;
    u8 mode;
    u8 escapeFacing;
    u8 zoneX1;
    u8 zoneY1;
    u8 zoneX2;
    u8 zoneY2;
    u8 goalX;
    u8 goalY;
    s8 avoidX;
    s8 avoidY;
};

static const struct GradoEscortGoalSpec sGradoEscortGoals[] = {
    /* CH-11: Grain Wagons march east to Ration Depot (23,7)..(25,9), primary (24,8),
     * entering the depot cleanly via AI_ACTION_ESCAPE (facing 5) so (24,8) stays clear for Seize. */
    {
        .chapterIndex = GRADO_CHAPTER_CH11,
        .charId       = GRADO_CHAR_CH11_GRAIN_WAGON,
        .mode         = GRADO_ESCORT_MODE_ESCAPE_ZONE,
        .escapeFacing = 5,
        .zoneX1 = 23, .zoneY1 = 7, .zoneX2 = 25, .zoneY2 = 9,
        .goalX  = 24, .goalY  = 8,
        .avoidX = -1, .avoidY = -1,
    },
    /* CH-15: Rausten Envoy marches to Temple Hall (20,6)..(22,8), primary (20,8),
     * staying alive on the map while keeping throne (21,7) unobstructed for Amelia. */
    {
        .chapterIndex = GRADO_CHAPTER_CH15,
        .charId       = GRADO_CHAR_CH15_ENVOY,
        .mode         = GRADO_ESCORT_MODE_ARRIVE_STAY,
        .escapeFacing = 5,
        .zoneX1 = 20, .zoneY1 = 6, .zoneX2 = 22, .zoneY2 = 8,
        .goalX  = 20, .goalY  = 8,
        .avoidX = 21, .avoidY = 7,
    },
    /* CH-16: Evacuee squads march west to (1,6..10) and escape off the western edge. */
    {
        .chapterIndex = GRADO_CHAPTER_CH16,
        .charId       = GRADO_CHAR_CH16_EVACUEE,
        .mode         = GRADO_ESCORT_MODE_ESCAPE_ZONE,
        .escapeFacing = FACING_LEFT,
        .zoneX1 = 1, .zoneY1 = 6, .zoneX2 = 1, .zoneY2 = 10,
        .goalX  = 1, .goalY  = 8,
        .avoidX = -1, .avoidY = -1,
    },
};

static int GradoAi_AbsDiff(int a, int b)
{
    return (a >= b) ? (a - b) : (b - a);
}

static int GradoAi_IsInZone(const struct GradoEscortGoalSpec * spec, int x, int y)
{
    return (x >= spec->zoneX1 && x <= spec->zoneX2
         && y >= spec->zoneY1 && y <= spec->zoneY2) ? 1 : 0;
}

static int GradoAi_IsAvoidTile(const struct GradoEscortGoalSpec * spec, int x, int y)
{
    return (spec->avoidX >= 0 && x == spec->avoidX && y == spec->avoidY) ? 1 : 0;
}

/* Return 1 only when hostile unit u cannot move during the next Enemy Phase:
 * - Berserked units ignore stay/guard scripts.
 * - AI_UNIT_CONFIG_FLAG_STAY prevents movement across heal, escape, and combat.
 * - Otherwise u must stay in Script B (AI_B_03), stay/do-nothing in Script A
 *   (AI_A_03..AI_A_06), not have escape flag AI_UNIT_FLAG_3, and not trigger
 *   DecideHealOrEscape recovery under gAI3HealingThresholdTable. */
static int GradoAi_IsEnemyStrictlyImmobile(const struct Unit * u)
{
    int healIdx;
    int hpPct;
    const struct AiHealThreshold * thr;

    if (u->statusIndex == UNIT_STATUS_BERSERK)
        return 0;
    if ((u->ai_config & AI_UNIT_CONFIG_FLAG_STAY) != 0)
        return 1;
    if ((u->aiFlags & AI_UNIT_FLAG_3) != 0)
        return 0;
    if (u->ai2 != AI_B_03)
        return 0;
    if (u->ai1 < AI_A_03 || u->ai1 > AI_A_06)
        return 0;

    healIdx = u->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK;
    if (healIdx >= 5)
        return 0;
    thr = &gAI3HealingThresholdTable[healIdx];
    hpPct = (u->maxHP > 0) ? ((u->curHP * 100) / u->maxHP) : 100;
    if ((u->aiFlags & AI_UNIT_FLAG_0) != 0)
        return (hpPct >= thr->exitThreshold) ? 1 : 0;
    return (hpPct >= thr->enterThreshold) ? 1 : 0;
}

static void GradoAi_MarkAttackRangeTile(int cx, int cy, int minR, int maxR)
{
    int dy, dx;

    for (dy = -maxR; dy <= maxR; dy++)
    {
        int ty = cy + dy;
        int ady = (dy < 0) ? -dy : dy;
        int rem;

        if (ty < 0 || ty >= gBmMapSize.y)
            continue;
        rem = maxR - ady;
        for (dx = -rem; dx <= rem; dx++)
        {
            int tx = cx + dx;
            int dist = ady + ((dx < 0) ? -dx : dx);

            if (tx < 0 || tx >= gBmMapSize.x)
                continue;
            if (dist >= minR)
                gBmMapRange[ty][tx] = 1;
        }
    }
}

/* Populate gBmMapOther with exact count of hostile units able to attack each tile next turn.
 * Unlike vanilla AiFillDangerMap, this checks every usable weapon (e.g. Krahl's Longbow in
 * addition to Steel Axe), keeps stationary AI_B_03/STAY enemies anchored to their tile, and
 * clears the active escort plus every other un-acted green escort during hostile movement
 * floods so 1-tile corridors cannot hide enemy reach behind vacating escorts. */
static void GradoAi_FillExactHostileDangerMap(void)
{
    int i, j, ix, iy;
    u8 savedX[24];
    u8 savedY[24];
    u8 savedOcc[24];
    int savedCount = 0;
    u8 activeId = (u8)gActiveUnitId;

    BmMapFill(gBmMapOther, 0);

    /* Temporarily clear gActiveUnit and any other un-acted green escort unit that can still
     * vacate its tile later in this same Green Phase. */
    if (gActiveUnit->xPos >= 0 && gActiveUnit->xPos < gBmMapSize.x
        && gActiveUnit->yPos >= 0 && gActiveUnit->yPos < gBmMapSize.y
        && gBmMapUnit[gActiveUnit->yPos][gActiveUnit->xPos] != 0)
    {
        savedX[savedCount] = (u8)gActiveUnit->xPos;
        savedY[savedCount] = (u8)gActiveUnit->yPos;
        savedOcc[savedCount] = gBmMapUnit[gActiveUnit->yPos][gActiveUnit->xPos];
        gBmMapUnit[gActiveUnit->yPos][gActiveUnit->xPos] = 0;
        savedCount++;
    }
    for (i = FACTION_GREEN + 1; i < FACTION_RED && savedCount < 24; i++)
    {
        struct Unit * g = GetUnit(i);

        if (!UNIT_IS_VALID(g) || g == gActiveUnit)
            continue;
        if (g->state & (US_HIDDEN | US_DEAD | US_NOT_DEPLOYED | US_BIT16 | US_UNSELECTABLE | US_HAS_MOVED_AI))
            continue;
        if (g->ai2 != GRADO_AI_B_ESCORT_DEST)
            continue;
        if (g->xPos < 0 || g->xPos >= gBmMapSize.x || g->yPos < 0 || g->yPos >= gBmMapSize.y)
            continue;
        if (gBmMapUnit[g->yPos][g->xPos] == 0)
            continue;
        savedX[savedCount] = (u8)g->xPos;
        savedY[savedCount] = (u8)g->yPos;
        savedOcc[savedCount] = gBmMapUnit[g->yPos][g->xPos];
        gBmMapUnit[g->yPos][g->xPos] = 0;
        savedCount++;
    }

    for (i = 1; i < 0xC0; i++)
    {
        struct Unit * u = GetUnit(i);
        int stationary;
        int hasWeapon = 0;
        u8 uId;

        if (!UNIT_IS_VALID(u))
            continue;
        if (u->state & (US_HIDDEN | US_DEAD | US_NOT_DEPLOYED | US_BIT16))
            continue;
        uId = (u8)u->index;
        if (AreUnitsAllied(activeId, uId))
            continue;

        for (j = 0; j < UNIT_ITEM_COUNT && u->items[j] != 0; j++)
        {
            if (CanUnitUseWeapon(u, u->items[j]))
            {
                hasWeapon = 1;
                break;
            }
        }
        if (!hasWeapon)
            continue;

        stationary = GradoAi_IsEnemyStrictlyImmobile(u);
        if (!stationary)
            GenerateUnitMovementMap(u);

        BmMapFill(gBmMapRange, 0);
        for (j = 0; j < UNIT_ITEM_COUNT && u->items[j] != 0; j++)
        {
            u16 item = u->items[j];
            int minR, maxR;

            if (!CanUnitUseWeapon(u, item))
                continue;
            minR = GetItemMinRange(item);
            maxR = GetItemMaxRange(item);

            if (stationary)
            {
                GradoAi_MarkAttackRangeTile(u->xPos, u->yPos, minR, maxR);
            }
            else
            {
                for (iy = gBmMapSize.y - 1; iy >= 0; iy--)
                {
                    for (ix = gBmMapSize.x - 1; ix >= 0; ix--)
                    {
                        u8 occ;

                        if (gBmMapMovement[iy][ix] > MAP_MOVEMENT_MAX)
                            continue;
                        occ = gBmMapUnit[iy][ix];
                        if (occ != 0 && occ != uId && occ != activeId)
                        {
                            struct Unit * occUnit = GetUnit(occ);
                            /* Mobile or recovery-eligible allied enemies can vacate this tile
                             * earlier in Enemy Phase; only opposing or strictly immobile allies
                             * permanently block it. */
                            if (!AreUnitsAllied(uId, occ) || !UNIT_IS_VALID(occUnit)
                                || GradoAi_IsEnemyStrictlyImmobile(occUnit))
                                continue;
                        }
                        GradoAi_MarkAttackRangeTile(ix, iy, minR, maxR);
                    }
                }
            }
        }

        for (iy = gBmMapSize.y - 1; iy >= 0; iy--)
        {
            for (ix = gBmMapSize.x - 1; ix >= 0; ix--)
            {
                if (gBmMapRange[iy][ix] != 0 && gBmMapOther[iy][ix] < 255)
                    gBmMapOther[iy][ix]++;
            }
        }
    }

    for (i = savedCount - 1; i >= 0; i--)
        gBmMapUnit[savedY[i]][savedX[i]] = savedOcc[i];
}

s8 GradoAi_DecideEscortMove(const void * arg)
{
    const struct GradoEscortGoalSpec * spec = NULL;
    int i, ix, iy;
    int bestX, bestY;

    (void)arg;

    if (!UNIT_IS_VALID(gActiveUnit))
        return 1;

    for (i = 0; i < (int)(sizeof(sGradoEscortGoals) / sizeof(sGradoEscortGoals[0])); i++)
    {
        if (sGradoEscortGoals[i].chapterIndex == gPlaySt.chapterIndex
            && sGradoEscortGoals[i].charId == gActiveUnit->pCharacterData->number)
        {
            spec = &sGradoEscortGoals[i];
            break;
        }
    }
    if (spec == NULL)
        return 1;

    GradoAi_FillExactHostileDangerMap();
    GenerateUnitMovementMap(gActiveUnit);

    if (spec->mode == GRADO_ESCORT_MODE_ESCAPE_ZONE)
    {
        int foundEsc = 0;
        int bestKey1 = 0x7FFF;
        int bestKey2 = 0x7FFF;
        int isLineExit = (spec->zoneX1 == spec->zoneX2 || spec->zoneY1 == spec->zoneY2);

        bestX = gActiveUnit->xPos;
        bestY = gActiveUnit->yPos;

        for (iy = spec->zoneY1; iy <= spec->zoneY2; iy++)
        {
            if (iy < 0 || iy >= gBmMapSize.y)
                continue;
            for (ix = spec->zoneX1; ix <= spec->zoneX2; ix++)
            {
                int key1, key2;

                if (ix < 0 || ix >= gBmMapSize.x)
                    continue;
                if (gBmMapMovement[iy][ix] > MAP_MOVEMENT_MAX)
                    continue;
                if (gBmMapUnit[iy][ix] != 0 && gBmMapUnit[iy][ix] != (u8)gActiveUnitId)
                    continue;

                if (isLineExit)
                {
                    key1 = gBmMapMovement[iy][ix];
                    key2 = GradoAi_AbsDiff(ix, spec->goalX) + GradoAi_AbsDiff(iy, spec->goalY);
                }
                else
                {
                    key1 = GradoAi_AbsDiff(ix, spec->goalX) + GradoAi_AbsDiff(iy, spec->goalY);
                    key2 = gBmMapMovement[iy][ix];
                }

                if (!foundEsc || key1 < bestKey1 || (key1 == bestKey1 && key2 < bestKey2))
                {
                    foundEsc = 1;
                    bestKey1 = key1;
                    bestKey2 = key2;
                    bestX = ix;
                    bestY = iy;
                }
            }
        }

        if (foundEsc)
        {
            AiSetDecision(bestX, bestY, AI_ACTION_ESCAPE, bestX, bestY, spec->escapeFacing, 0);
            return 1;
        }
    }
    else
    {
        /* ARRIVE_STAY mode (CH-15 Envoy): if any safe (danger == 0) non-avoid tile inside the
         * destination zone is reachable this turn, step into (or remain inside) it while keeping
         * avoidX/Y free. If all zone tiles are threatened, fall through to retreat to safety. */
        int foundZone = 0;
        int bestDist = 0x7FFF;
        int curInZone = GradoAi_IsInZone(spec, gActiveUnit->xPos, gActiveUnit->yPos)
                     && !GradoAi_IsAvoidTile(spec, gActiveUnit->xPos, gActiveUnit->yPos);

        bestX = gActiveUnit->xPos;
        bestY = gActiveUnit->yPos;

        if (curInZone && gBmMapOther[gActiveUnit->yPos][gActiveUnit->xPos] == 0)
        {
            AiSetDecision(gActiveUnit->xPos, gActiveUnit->yPos, AI_ACTION_NONE, 0, 0, 0, 0);
            return 1;
        }

        for (iy = spec->zoneY1; iy <= spec->zoneY2; iy++)
        {
            if (iy < 0 || iy >= gBmMapSize.y)
                continue;
            for (ix = spec->zoneX1; ix <= spec->zoneX2; ix++)
            {
                int dist;

                if (ix < 0 || ix >= gBmMapSize.x)
                    continue;
                if (GradoAi_IsAvoidTile(spec, ix, iy))
                    continue;
                if (gBmMapMovement[iy][ix] > MAP_MOVEMENT_MAX)
                    continue;
                if (gBmMapUnit[iy][ix] != 0 && gBmMapUnit[iy][ix] != (u8)gActiveUnitId)
                    continue;
                if (gBmMapOther[iy][ix] != 0)
                    continue;

                dist = GradoAi_AbsDiff(ix, spec->goalX) + GradoAi_AbsDiff(iy, spec->goalY);
                if (!foundZone || dist < bestDist)
                {
                    foundZone = 1;
                    bestDist = dist;
                    bestX = ix;
                    bestY = iy;
                }
            }
        }

        if (foundZone)
        {
            AiSetDecision(bestX, bestY, AI_ACTION_NONE, 0, 0, 0, 0);
            return 1;
        }
    }

    /* Route toward goalX/goalY: prefer unit-aware pathfinding, falling back to terrain-only
     * distance when a hostile unit blocks the sole chokepoint (e.g. Krahl on CH-11 bridge). */
    GenerateUnitExtendedMovementMapOnRangeAt(spec->goalX, spec->goalY, gActiveUnit);
    if (gBmMapRange[gActiveUnit->yPos][gActiveUnit->xPos] >= MAP_MOVEMENT_MAX)
        GenerateExtendedMovementMapOnRange(spec->goalX, spec->goalY, GetUnitMovementCost(gActiveUnit));

    GenerateUnitMovementMap(gActiveUnit);

    {
        int found = 0;
        int bestDanger = 0x7FFF;
        int bestPath = 0x7FFF;
        int bestManh = 0x7FFF;

        bestX = gActiveUnit->xPos;
        bestY = gActiveUnit->yPos;

        for (iy = gBmMapSize.y - 1; iy >= 0; iy--)
        {
            for (ix = gBmMapSize.x - 1; ix >= 0; ix--)
            {
                int danger, pathDist, manh, better;

                if (GradoAi_IsAvoidTile(spec, ix, iy))
                    continue;
                if (gBmMapMovement[iy][ix] > MAP_MOVEMENT_MAX)
                    continue;
                if (gBmMapUnit[iy][ix] != 0 && gBmMapUnit[iy][ix] != (u8)gActiveUnitId)
                    continue;

                danger = gBmMapOther[iy][ix];
                pathDist = gBmMapRange[iy][ix];
                manh = GradoAi_AbsDiff(ix, spec->goalX) + GradoAi_AbsDiff(iy, spec->goalY);

                better = 0;
                if (!found)
                    better = 1;
                else if (danger != bestDanger)
                    better = (danger < bestDanger);
                else if (pathDist != bestPath)
                    better = (pathDist < bestPath);
                else if (manh != bestManh)
                    better = (manh < bestManh);

                if (better)
                {
                    found = 1;
                    bestDanger = danger;
                    bestPath = pathDist;
                    bestManh = manh;
                    bestX = ix;
                    bestY = iy;
                }
            }
        }
    }

    AiSetDecision(bestX, bestY, AI_ACTION_NONE, 0, 0, 0, 0);
    return 1;
}

s8 AiTryExecScriptB(void)
{
    if (UNIT_IS_VALID(gActiveUnit) && gActiveUnit->ai2 == GRADO_AI_B_ESCORT_DEST)
        return GradoAi_DecideEscortMove(NULL);

    return GradoNative_AiTryExecScriptB();
}
