#ifndef GUARD_GRADO_ENDING_RULES_H
#define GUARD_GRADO_ENDING_RULES_H

#include "bmreliance.h"
#include "bmunit.h"
#include "ending_details.h"
#include "grado_campaign_state.h"
#include "grado_roster.h"

struct Unit * GetUnitForCharacterEnding(int pid);

/*
 * Production paired-ending eligibility and resolution rules for Restoration of
 * Grado M7 (#335). Included by providers/ending_details.c (target ROM) and
 * directly exercised by m7/test_m7_supports_endings.c (host test harness).
 */

static inline bool GradoEnding_IsCoreRetired(int pid)
{
    enum GradoStateSymbol sym;
    u16 value = 0;

    switch (pid)
    {
        case GRADO_CHAR_DUESSEL:
            sym = GRADO_STATE_RETREAT_DUESSEL;
            break;
        case GRADO_CHAR_NATASHA:
            sym = GRADO_STATE_RETREAT_NATASHA;
            break;
        case GRADO_CHAR_KNOLL:
            sym = GRADO_STATE_RETREAT_KNOLL;
            break;
        case GRADO_CHAR_CORMAG:
            sym = GRADO_STATE_RETREAT_CORMAG;
            break;
        default:
            return false;
    }

    return GradoState_ReadSymbol(sym, 99u, &value) == GRADO_STATE_VALUE_VALID && value != 0;
}

static inline bool GradoEnding_IsUnitUnavailableForPair(int pid)
{
    struct Unit * unit = GetUnitFromCharId(pid);
    if (unit == NULL)
    {
        return true;
    }
    if ((unit->state & US_DEAD) != 0)
    {
        return true;
    }
    return GradoEnding_IsCoreRetired(pid);
}

static inline int GradoEnding_GetASupporterPid(struct Unit * unit)
{
    int i;
    if (unit == NULL)
    {
        return 0;
    }
    for (i = 0; i < UNIT_SUPPORT_MAX_COUNT; i++)
    {
        if (GetUnitSupportLevel(unit, i) == SUPPORT_LEVEL_A)
        {
            return GetUnitSupporterCharacter(unit, i);
        }
    }
    return 0;
}

static inline bool GradoEnding_DoesUnitHavePairedEnding(
    const struct CharacterEndingEnt * pairingEnt, struct Unit * unit)
{
    int pidA;
    int pidB;

    if (unit == NULL || unit->pCharacterData == NULL)
    {
        return false;
    }

    pidA = unit->pCharacterData->number;
    pidB = GradoEnding_GetASupporterPid(unit);

    if (pidB == 0)
    {
        return false;
    }

    if (GradoEnding_IsUnitUnavailableForPair(pidA))
    {
        return false;
    }

    if (GradoEnding_IsUnitUnavailableForPair(pidB))
    {
        return false;
    }

    for (; pairingEnt->type != CHARACTER_ENDING_NONE; pairingEnt++)
    {
        if (pairingEnt->type != CHARACTER_ENDING_PAIRED)
        {
            continue;
        }
        if (pairingEnt->pidA == pidA && pairingEnt->pidB == pidB)
        {
            return true;
        }
        if (pairingEnt->pidA == pidB && pairingEnt->pidB == pidA)
        {
            return true;
        }
    }

    return false;
}

static inline const struct CharacterEndingEnt * GradoEnding_SelectNextEntry(
    const struct CharacterEndingEnt * cursor,
    const struct CharacterEndingEnt * tableStart,
    u32 * pidShownFlags,
    struct Unit ** outUnitA,
    struct Unit ** outUnitB)
{
    *outUnitA = NULL;
    *outUnitB = NULL;

    for (; cursor->type != CHARACTER_ENDING_NONE; cursor++)
    {
        if ((pidShownFlags[cursor->pidA >> 5] >> (cursor->pidA & 0x1f)) & 1u)
        {
            continue;
        }
        if (cursor->pidB != 0)
        {
            if ((pidShownFlags[cursor->pidB >> 5] >> (cursor->pidB & 0x1f)) & 1u)
            {
                continue;
            }
        }

        *outUnitA = GetUnitForCharacterEnding(cursor->pidA);
        if (*outUnitA == NULL)
        {
            continue;
        }

        if (cursor->type == CHARACTER_ENDING_SOLO)
        {
            if (GradoEnding_DoesUnitHavePairedEnding(tableStart, *outUnitA))
            {
                continue;
            }
        }
        else if (cursor->type == CHARACTER_ENDING_PAIRED)
        {
            *outUnitB = GetUnitForCharacterEnding(cursor->pidB);
            if (*outUnitB == NULL)
            {
                continue;
            }
            if (GradoEnding_GetASupporterPid(*outUnitA) != cursor->pidB)
            {
                continue;
            }
            if (GradoEnding_IsUnitUnavailableForPair(cursor->pidA))
            {
                continue;
            }
            if (GradoEnding_IsUnitUnavailableForPair(cursor->pidB))
            {
                continue;
            }
        }

        pidShownFlags[cursor->pidA >> 5] |= 1u << (cursor->pidA & 0x1f);
        if (cursor->pidB != 0)
        {
            pidShownFlags[cursor->pidB >> 5] |= 1u << (cursor->pidB & 0x1f);
        }
        return cursor;
    }

    return cursor;
}

#endif /* GUARD_GRADO_ENDING_RULES_H */
