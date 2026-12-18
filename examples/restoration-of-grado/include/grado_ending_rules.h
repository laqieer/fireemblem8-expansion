#ifndef GUARD_GRADO_ENDING_RULES_H
#define GUARD_GRADO_ENDING_RULES_H

#include "bmreliance.h"
#include "bmunit.h"
#include "ending_details.h"
#include "constants/characters.h"
#include "constants/msg.h"
#include "grado_campaign_state.h"
#include "grado_roster.h"

struct Unit * GetUnitForCharacterEnding(int pid);
char * GetPidDefeatedEndingString(int pid);

/*
 * Production paired-ending eligibility, title lookup, defeat classification,
 * state-dependent #324 ending dispatch, and displayed-text resolution rules
 * for Restoration of Grado M7 (#335). Included by providers/ending_details.c
 * (target ROM) and directly exercised by m7/test_m7_supports_endings.c (host
 * test harness).
 */

#define GRADO_ENDING_TITLE_LUT_ENTRIES \
    { GRADO_CHAR_AMELIA,  GRADO_MSG_UI_NAME_CHAR_AMELIA }, \
    { GRADO_CHAR_DUESSEL, GRADO_MSG_UI_NAME_CHAR_DUESSEL }, \
    { GRADO_CHAR_KNOLL,   GRADO_MSG_UI_NAME_CHAR_KNOLL }, \
    { GRADO_CHAR_CORMAG,  GRADO_MSG_UI_NAME_CHAR_CORMAG }, \
    { GRADO_CHAR_NATASHA, GRADO_MSG_UI_NAME_CHAR_NATASHA }, \
    { GRADO_CHAR_ODO,     GRADO_MSG_UI_NAME_CHAR_ODO }, \
    { GRADO_CHAR_REVA,    GRADO_MSG_UI_NAME_CHAR_REVA }, \
    { GRADO_CHAR_REIN,    GRADO_MSG_UI_NAME_CHAR_REIN }, \
    { GRADO_CHAR_ELNA,    GRADO_MSG_UI_NAME_CHAR_ELNA }, \
    { GRADO_CHAR_FALK,    GRADO_MSG_UI_NAME_CHAR_FALK }, \
    { GRADO_CHAR_PERRIN,  GRADO_MSG_UI_NAME_CHAR_PERRIN }, \
    { GRADO_CHAR_VERA,    GRADO_MSG_UI_NAME_CHAR_VERA }, \
    { GRADO_CHAR_HALRIC,  GRADO_MSG_UI_NAME_CHAR_HALRIC }, \
    { CHARACTER_GERIK,    MSG_7FB }, \
    { CHARACTER_TETHYS,   MSG_7FD }, \
    { CHARACTER_MARISA,   MSG_7FF }, \
    { CHARACTER_VANESSA,  MSG_7DF }, \
    { CHARACTER_FRANZ,    MSG_7DB }, \
    { CHARACTER_NEIMI,    MSG_7E3 }, \
    { CHARACTER_COLM,     MSG_7E5 }, \
    { CHARACTER_SALEH,    MSG_801 }, \
    { CHARACTER_EWAN,     MSG_803 }, \
    { CHARACTER_ARTUR,    MSG_7F9 }, \
    { CHARACTER_LARACHEL, MSG_805 }, \
    { CHARACTER_DOZLA,    MSG_807 }, \
    { CHARACTER_TANA,     MSG_815 }, \
    { CHARACTER_NONE,     0 }

/*
 * Grado defeat classification table (Finding 4937647487):
 * - Grado's 4 core retreaters (Duessel, Natasha, Knoll, Cormag) survive wounded
 *   and retire (DEFEAT_WOUNDED_REMAINED).
 * - Every non-core playable character (explicitly including Rein/CHARACTER_INNES
 *   and L'Arachel/CHARACTER_LARACHEL, which were stock FE8 retreaters) suffers
 *   permanent death (DEFEAT_DIED).
 */
#define GRADO_ENDING_DEFEAT_LUT_ENTRIES \
    { GRADO_CHAR_AMELIA,  DEFEAT_DIED }, \
    { GRADO_CHAR_DUESSEL, DEFEAT_WOUNDED_REMAINED }, \
    { GRADO_CHAR_KNOLL,   DEFEAT_WOUNDED_REMAINED }, \
    { GRADO_CHAR_CORMAG,  DEFEAT_WOUNDED_REMAINED }, \
    { GRADO_CHAR_NATASHA, DEFEAT_WOUNDED_REMAINED }, \
    { GRADO_CHAR_ODO,     DEFEAT_DIED }, \
    { GRADO_CHAR_REVA,    DEFEAT_DIED }, \
    { GRADO_CHAR_REIN,    DEFEAT_DIED }, \
    { GRADO_CHAR_ELNA,    DEFEAT_DIED }, \
    { GRADO_CHAR_FALK,    DEFEAT_DIED }, \
    { GRADO_CHAR_PERRIN,  DEFEAT_DIED }, \
    { GRADO_CHAR_VERA,    DEFEAT_DIED }, \
    { GRADO_CHAR_HALRIC,  DEFEAT_DIED }, \
    { CHARACTER_GERIK,    DEFEAT_DIED }, \
    { CHARACTER_TETHYS,   DEFEAT_DIED }, \
    { CHARACTER_MARISA,   DEFEAT_DIED }, \
    { CHARACTER_VANESSA,  DEFEAT_DIED }, \
    { CHARACTER_FRANZ,    DEFEAT_DIED }, \
    { CHARACTER_NEIMI,    DEFEAT_DIED }, \
    { CHARACTER_COLM,     DEFEAT_DIED }, \
    { CHARACTER_SALEH,    DEFEAT_DIED }, \
    { CHARACTER_EWAN,     DEFEAT_DIED }, \
    { CHARACTER_ARTUR,    DEFEAT_DIED }, \
    { CHARACTER_LARACHEL, DEFEAT_DIED }, \
    { CHARACTER_DOZLA,    DEFEAT_DIED }, \
    { CHARACTER_TANA,     DEFEAT_DIED }, \
    { CHARACTER_NONE,     DEFEAT_DIED }

static inline int GradoEnding_GetPidTitleTextId(
    const struct EndingTitleEnt * lut, int pid)
{
    const struct EndingTitleEnt * ent;

    if (lut == NULL)
    {
        return 0;
    }

    for (ent = lut; ent->pid != 0; ent++)
    {
        if (ent->pid == pid)
        {
            return ent->titleTextId;
        }
    }

    return 0;
}

static inline int GradoEnding_GetPidDefeatType(
    const struct EndingDefeatEnt * lut, int pid)
{
    const struct EndingDefeatEnt * ent;

    if (lut != NULL)
    {
        for (ent = lut; ent->pid != 0; ent++)
        {
            if (ent->pid == pid)
            {
                return ent->defeatType;
            }
        }
    }

    return DEFEAT_DIED;
}

static inline bool GradoEnding_IsCoreRetreaterPid(int pid)
{
    return pid == GRADO_CHAR_DUESSEL
        || pid == GRADO_CHAR_NATASHA
        || pid == GRADO_CHAR_KNOLL
        || pid == GRADO_CHAR_CORMAG;
}

static inline u16 GradoEnding_ReadState(enum GradoStateSymbol sym)
{
    u16 value = 0;

    if (GradoState_ReadSymbol(sym, GRADO_CHAPTER_CHFINAL, &value) == GRADO_STATE_VALUE_VALID)
    {
        return value;
    }

    return 0;
}

static inline bool GradoEnding_IsCoreRetired(int pid)
{
    enum GradoStateSymbol sym;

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

    return GradoEnding_ReadState(sym) != 0;
}

static inline bool GradoEnding_IsUnitCoreRetired(const struct Unit * unit)
{
    int pid;

    if (unit == NULL || unit->pCharacterData == NULL)
    {
        return false;
    }

    pid = unit->pCharacterData->number;
    if (!GradoEnding_IsCoreRetreaterPid(pid))
    {
        return false;
    }

    return GradoEnding_IsCoreRetired(pid) || ((unit->state & US_DEAD) != 0);
}

static inline int GradoEnding_GetPermadeathEpitaphTextId(int pid)
{
    switch (pid)
    {
        case GRADO_CHAR_ODO:      return GRADO_MSG_END_SOLO_ODO_DEAD;
        case GRADO_CHAR_REVA:     return GRADO_MSG_END_SOLO_REVA_DEAD;
        case GRADO_CHAR_REIN:     return GRADO_MSG_END_SOLO_REIN_DEAD;
        case GRADO_CHAR_ELNA:     return GRADO_MSG_END_SOLO_ELNA_DEAD;
        case GRADO_CHAR_FALK:     return GRADO_MSG_END_SOLO_FALK_DEAD;
        case GRADO_CHAR_PERRIN:   return GRADO_MSG_END_SOLO_PERRIN_DEAD;
        case GRADO_CHAR_VERA:     return GRADO_MSG_END_SOLO_VERA_DEAD;
        case GRADO_CHAR_HALRIC:   return GRADO_MSG_END_SOLO_HALRIC_DEAD;
        case CHARACTER_GERIK:     return GRADO_MSG_END_SOLO_GERIK_DEAD;
        case CHARACTER_TETHYS:    return GRADO_MSG_END_SOLO_TETHYS_DEAD;
        case CHARACTER_MARISA:    return GRADO_MSG_END_SOLO_MARISA_DEAD;
        case CHARACTER_VANESSA:   return GRADO_MSG_END_SOLO_VANESSA_DEAD;
        case CHARACTER_FRANZ:     return GRADO_MSG_END_SOLO_FRANZ_DEAD;
        case CHARACTER_NEIMI:     return GRADO_MSG_END_SOLO_NEIMI_DEAD;
        case CHARACTER_COLM:      return GRADO_MSG_END_SOLO_COLM_DEAD;
        case CHARACTER_SALEH:     return GRADO_MSG_END_SOLO_SALEH_DEAD;
        case CHARACTER_EWAN:      return GRADO_MSG_END_SOLO_EWAN_DEAD;
        case CHARACTER_ARTUR:     return GRADO_MSG_END_SOLO_ARTUR_DEAD;
        case CHARACTER_LARACHEL:  return GRADO_MSG_END_SOLO_LARACHEL_DEAD;
        case CHARACTER_DOZLA:     return GRADO_MSG_END_SOLO_DOZLA_DEAD;
        case CHARACTER_TANA:      return GRADO_MSG_END_SOLO_TANA_DEAD;
        default:                  return 0;
    }
}

static inline bool GradoEnding_IsPair(
    const struct CharacterEndingEnt * entry, int a, int b)
{
    return (entry->pidA == a && entry->pidB == b)
        || (entry->pidA == b && entry->pidB == a);
}

/*
 * Resolve the exact state-dependent #324 ending textId for a selected solo or
 * paired ending entry using GRADO_STATE_DIRECTION (1..4) and prior campaign
 * state flags read via GradoState_ReadSymbol.
 */
static inline int GradoEnding_ResolveEndingTextId(
    const struct CharacterEndingEnt * entry,
    const struct Unit * unitA,
    const struct Unit * unitB)
{
    u16 dir;

    (void)unitB;
    if (entry == NULL)
    {
        return 0;
    }

    dir = GradoEnding_ReadState(GRADO_STATE_DIRECTION);

    if (entry->type == CHARACTER_ENDING_PAIRED)
    {
        if (GradoEnding_IsPair(entry, GRADO_CHAR_AMELIA, GRADO_CHAR_REVA))
        {
            if (GradoEnding_ReadState(GRADO_STATE_VILLAGE) == GRADO_VILLAGE_SELF)
            {
                return GRADO_MSG_END_PAIR_SUP_010_SELF;
            }
        }
        else if (GradoEnding_IsPair(entry, GRADO_CHAR_KNOLL, CHARACTER_LARACHEL))
        {
            if (GradoEnding_ReadState(GRADO_STATE_RAUSTEN_MED) == GRADO_RAUSTEN_MED_REFUSE)
            {
                return GRADO_MSG_END_PAIR_SUP_016_MED_REFUSE;
            }
        }
        else if (GradoEnding_IsPair(entry, GRADO_CHAR_CORMAG, GRADO_CHAR_FALK))
        {
            if (GradoEnding_ReadState(GRADO_STATE_WYVERN) == GRADO_WYVERN_SHIELD)
            {
                return GRADO_MSG_END_PAIR_SUP_017_WYVERN_SHIELD;
            }
        }
        else if (GradoEnding_IsPair(entry, GRADO_CHAR_CORMAG, CHARACTER_TANA))
        {
            if (dir == GRADO_DIR_FOREIGN)
            {
                return GRADO_MSG_END_PAIR_SUP_019_FOREIGN;
            }
        }
        else if (GradoEnding_IsPair(entry, GRADO_CHAR_REIN, GRADO_CHAR_REVA))
        {
            if (GradoEnding_ReadState(GRADO_STATE_SALTROAD) == GRADO_SALTROAD_AUTONOMY)
            {
                return GRADO_MSG_END_PAIR_SUP_033_AUTONOMY;
            }
        }
        else if (GradoEnding_IsPair(entry, CHARACTER_ARTUR, CHARACTER_LARACHEL))
        {
            if (GradoEnding_ReadState(GRADO_STATE_RAUSTEN_MED) == GRADO_RAUSTEN_MED_FULL)
            {
                return GRADO_MSG_END_PAIR_SUP_038_MED_FULL;
            }
        }
        else if (GradoEnding_IsPair(entry, CHARACTER_TANA, GRADO_CHAR_REIN))
        {
            if (GradoEnding_ReadState(GRADO_STATE_SALTROAD) == GRADO_SALTROAD_AUTONOMY)
            {
                return GRADO_MSG_END_PAIR_SUP_046_AUTONOMY;
            }
        }
        return entry->textId;
    }

    if (entry->type == CHARACTER_ENDING_SOLO)
    {
        switch (entry->pidA)
        {
            case GRADO_CHAR_AMELIA:
                if (GradoEnding_ReadState(GRADO_FLAG_CH18X_OPEN) != 0)
                {
                    return GRADO_MSG_END_SOLO_AMELIA_CH18X;
                }
                return GRADO_MSG_END_SOLO_AMELIA;

            case GRADO_CHAR_DUESSEL:
                if (GradoEnding_IsUnitCoreRetired(unitA) || GradoEnding_IsCoreRetired(GRADO_CHAR_DUESSEL))
                {
                    return GRADO_MSG_END_SOLO_DUESSEL_RETIRED;
                }
                return GRADO_MSG_END_SOLO_DUESSEL;

            case GRADO_CHAR_KNOLL:
                if (GradoEnding_IsUnitCoreRetired(unitA) || GradoEnding_IsCoreRetired(GRADO_CHAR_KNOLL))
                {
                    return GRADO_MSG_END_SOLO_KNOLL_RETIRED;
                }
                return GRADO_MSG_END_SOLO_KNOLL;

            case GRADO_CHAR_CORMAG:
                if (GradoEnding_IsUnitCoreRetired(unitA) || GradoEnding_IsCoreRetired(GRADO_CHAR_CORMAG))
                {
                    return GRADO_MSG_END_SOLO_CORMAG_RETIRED;
                }
                return GRADO_MSG_END_SOLO_CORMAG;

            case GRADO_CHAR_NATASHA:
                if (GradoEnding_IsUnitCoreRetired(unitA) || GradoEnding_IsCoreRetired(GRADO_CHAR_NATASHA))
                {
                    return GRADO_MSG_END_SOLO_NATASHA_RETIRED;
                }
                if (dir == GRADO_DIR_FOREIGN)
                {
                    return GRADO_MSG_END_SOLO_NATASHA_FOREIGN;
                }
                return GRADO_MSG_END_SOLO_NATASHA;

            case GRADO_CHAR_ODO:
                if (dir == GRADO_DIR_CENTRAL)
                {
                    return GRADO_MSG_END_SOLO_ODO_CENTRAL;
                }
                if (dir == GRADO_DIR_RECKONING)
                {
                    return GRADO_MSG_END_SOLO_ODO_RECKONING;
                }
                return GRADO_MSG_END_SOLO_ODO;

            case GRADO_CHAR_REVA:
            {
                u16 village = GradoEnding_ReadState(GRADO_STATE_VILLAGE);
                if (village == GRADO_VILLAGE_SELF)
                {
                    return GRADO_MSG_END_SOLO_REVA_SELF;
                }
                if (village == GRADO_VILLAGE_GARRISON)
                {
                    return GRADO_MSG_END_SOLO_REVA_GARRISON;
                }
                return GRADO_MSG_END_SOLO_REVA;
            }

            case GRADO_CHAR_REIN:
                if (GradoEnding_ReadState(GRADO_STATE_SALTROAD) == GRADO_SALTROAD_AUTONOMY)
                {
                    return GRADO_MSG_END_SOLO_REIN_AUTONOMY;
                }
                return GRADO_MSG_END_SOLO_REIN;

            case GRADO_CHAR_ELNA:
                if (GradoEnding_IsCoreRetired(GRADO_CHAR_NATASHA))
                {
                    return GRADO_MSG_END_SOLO_ELNA_NATASHA_RETIRED;
                }
                return GRADO_MSG_END_SOLO_ELNA;

            case GRADO_CHAR_FALK:
            {
                u16 wyvern = GradoEnding_ReadState(GRADO_STATE_WYVERN);
                if (wyvern == GRADO_WYVERN_SHIELD)
                {
                    return GRADO_MSG_END_SOLO_FALK_SHIELD;
                }
                if (wyvern == GRADO_WYVERN_DISBAND)
                {
                    return GRADO_MSG_END_SOLO_FALK_DISBAND;
                }
                return GRADO_MSG_END_SOLO_FALK;
            }

            case GRADO_CHAR_PERRIN:
                if (dir == GRADO_DIR_CENTRAL)
                {
                    return GRADO_MSG_END_SOLO_PERRIN_CENTRAL;
                }
                if (dir == GRADO_DIR_AUTONOMY)
                {
                    return GRADO_MSG_END_SOLO_PERRIN_AUTONOMY;
                }
                return GRADO_MSG_END_SOLO_PERRIN;

            case GRADO_CHAR_VERA:
            {
                bool truthPublic = (GradoEnding_ReadState(GRADO_STATE_TRUTH) == GRADO_TRUTH_FULL);
                bool knollRet = GradoEnding_IsCoreRetired(GRADO_CHAR_KNOLL);
                if (truthPublic && knollRet)
                {
                    return GRADO_MSG_END_SOLO_VERA_TRUTH_KNOLL_RETIRED;
                }
                if (truthPublic)
                {
                    return GRADO_MSG_END_SOLO_VERA_TRUTH;
                }
                if (knollRet)
                {
                    return GRADO_MSG_END_SOLO_VERA_KNOLL_RETIRED;
                }
                return GRADO_MSG_END_SOLO_VERA;
            }

            case GRADO_CHAR_HALRIC:
                if (GradoEnding_ReadState(GRADO_STATE_SALTROAD) == GRADO_SALTROAD_SUPPRESS)
                {
                    return GRADO_MSG_END_SOLO_HALRIC_SUPPRESS;
                }
                return GRADO_MSG_END_SOLO_HALRIC;

            case CHARACTER_VANESSA:
                if (dir == GRADO_DIR_FOREIGN)
                {
                    return GRADO_MSG_END_SOLO_VANESSA_FOREIGN;
                }
                return GRADO_MSG_END_SOLO_VANESSA;

            case CHARACTER_LARACHEL:
            {
                u16 med = GradoEnding_ReadState(GRADO_STATE_RAUSTEN_MED);
                if (med == GRADO_RAUSTEN_MED_FULL)
                {
                    return GRADO_MSG_END_SOLO_LARACHEL_MED_FULL;
                }
                if (med == GRADO_RAUSTEN_MED_REFUSE)
                {
                    return GRADO_MSG_END_SOLO_LARACHEL_MED_REFUSE;
                }
                return GRADO_MSG_END_SOLO_LARACHEL;
            }

            case CHARACTER_TANA:
                if (dir == GRADO_DIR_FOREIGN)
                {
                    return GRADO_MSG_END_SOLO_TANA_FOREIGN;
                }
                return GRADO_MSG_END_SOLO_TANA;

            default:
                return entry->textId;
        }
    }

    return entry->textId;
}

/*
 * Resolve the actual displayed text pointer for EndingBattleInitText:
 * 1. Grado's 4 core retreaters (Duessel, Natasha, Knoll, Cormag) when retired
 *    (GRADO_STATE_RETREAT_* != 0 OR US_DEAD) ALWAYS receive their authored #324
 *    wounded-retirement solo text (never permanent-death text).
 * 2. Permanently dead non-core characters (including Rein/CHARACTER_INNES and
 *    L'Arachel/CHARACTER_LARACHEL) with US_DEAD receive Grado's permanent-death
 *    location string + #324 epitaph via GetPidDefeatedEndingString (never
 *    wounded-survivor text).
 * 3. Active living solo and paired cards receive their exact state-dependent
 *    #324 ending text via GradoEnding_ResolveEndingTextId.
 */
static inline const char * GradoEnding_ResolveDisplayedText(
    const struct CharacterEndingEnt * entry,
    const struct Unit * unitA,
    const struct Unit * unitB)
{
    if (unitA != NULL && unitA->pCharacterData != NULL)
    {
        int pidA = unitA->pCharacterData->number;

        if (GradoEnding_IsUnitCoreRetired(unitA))
        {
            return GetStringFromIndex(
                GradoEnding_ResolveEndingTextId(entry, unitA, unitB));
        }

        if ((unitA->state & US_DEAD) != 0)
        {
            const char * defeatStr = GetPidDefeatedEndingString(pidA);
            if (defeatStr != NULL)
            {
                return defeatStr;
            }
        }
    }

    return GetStringFromIndex(
        GradoEnding_ResolveEndingTextId(entry, unitA, unitB));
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
