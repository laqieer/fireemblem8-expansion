#include "global.h"

#define MoveActiveUnit GradoNative_MoveActiveUnit
#include "../../../src/bmunit.c"
#undef MoveActiveUnit

void MoveActiveUnit(int x, int y)
{
    bool escaped;

    /* AiEscapeAction clears pCharacterData when a CH-04 civilian evacuates;
     * skip native movement cleanup (which dereferences pCharacterData->number)
     * whenever the active unit is null or cleared. */
    if (!UNIT_IS_VALID(gActiveUnit))
        return;

    escaped = ((gActiveUnit->state & US_BIT16) != 0);

    GradoNative_MoveActiveUnit(x, y);

    /* Preserve US_HIDDEN for units that escaped via a post-action Escape AREA
     * event so RefreshEntityBmMaps immediately vacates the exit tile. */
    if (escaped)
        gActiveUnit->state |= US_HIDDEN;
}
