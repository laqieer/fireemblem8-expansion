#include "global.h"

#include "bmcontainer.h"
#include "constants/chapters.h"
#include "../include/grado_roster.h"

#define HasConvoyAccess GradoNative_HasConvoyAccess
#include "../../../src/bmcontainer.c"
#undef HasConvoyAccess

bool8 HasConvoyAccess(void)
{
    /* Slot 5 is vanilla CHAPTER_L_5X (convoyless Ephraim gaiden), which Grado remaps to
     * main chapter CH-05 (Imperial Library) with full prep-screen and Supply convoy access. */
    if (!gGMData.state.bits.state_0 && gPlaySt.chapterIndex == GRADO_CHAPTER_CH05)
        return true;

    return GradoNative_HasConvoyAccess();
}
