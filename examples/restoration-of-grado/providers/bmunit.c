#include "global.h"

#define MoveActiveUnit GradoNative_MoveActiveUnit
#include "../../../src/bmunit.c"
#undef MoveActiveUnit

void MoveActiveUnit(int x, int y)
{
    bool escaped = (gActiveUnit != NULL && (gActiveUnit->state & US_BIT16) != 0);

    GradoNative_MoveActiveUnit(x, y);

    /* Preserve US_HIDDEN for units that escaped via a post-action Escape AREA
     * event so RefreshEntityBmMaps immediately vacates the exit tile. */
    if (escaped && gActiveUnit != NULL)
        gActiveUnit->state |= US_HIDDEN;
}
