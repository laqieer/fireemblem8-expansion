#include "global.h"
#include "bmunit.h"
#include "constants/chapters.h"
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"

#define CanUnitSeize GradoNative_CanUnitSeize
#include "../../../src/bmdifficulty.c"
#undef CanUnitSeize

s8 CanUnitSeize(struct Unit * unit)
{
    u16 duesselRetired = 0;

    if (unit == NULL || unit->pCharacterData == NULL)
        return FALSE;

    if (unit->pCharacterData->number == GRADO_CHAR_AMELIA)
        return TRUE;

    /* CH-02 allows active Duessel or Amelia to seize the Assembly Hall dais;
     * once Duessel has retired, Amelia alone seizes without softlock. */
    if (gPlaySt.chapterIndex == CHAPTER_L_2
        && unit->pCharacterData->number == GRADO_CHAR_DUESSEL)
    {
        if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, &duesselRetired)
            == GRADO_STATE_VALUE_VALID && duesselRetired == 0)
            return TRUE;
    }

    return FALSE;
}
