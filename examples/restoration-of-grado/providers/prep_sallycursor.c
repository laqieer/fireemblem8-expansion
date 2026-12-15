#define GetPlayerLeaderPid GradoNative_GetPlayerLeaderPid
#include "../../../src/prep_sallycursor.c"
#undef GetPlayerLeaderPid

#include "../include/grado_roster.h"

int GetPlayerLeaderPid(void)
{
    int i;
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    if (amelia != NULL && !(amelia->state & (US_DEAD | US_NOT_DEPLOYED)))
        return GRADO_CHAR_AMELIA;

    if (GetBattleMapKind() == BATTLEMAP_KIND_STORY && amelia != NULL)
        return GRADO_CHAR_AMELIA;

    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; ++i)
    {
        struct Unit * unit = GetUnit(i);
        if (!UNIT_IS_VALID(unit))
            continue;
        if (unit->state & (US_DEAD | US_NOT_DEPLOYED))
            continue;
        return unit->pCharacterData->number;
    }

    return GRADO_CHAR_AMELIA;
}
