#include "global.h"

#include "bmcontainer.h"
#include "constants/chapters.h"
#include "../include/grado_roster.h"

#define HasConvoyAccess GradoNative_HasConvoyAccess
#include "../../../src/bmcontainer.c"
#undef HasConvoyAccess

bool8 HasConvoyAccess(void)
{
    /* Restoration of Grado remaps CH-00 (slot 0), CH-01 (slot 1), and CH-05 (slot 5)
     * with non-vanilla chapter metadata, so core IsVanillaConvoylessChapter() enables
     * Supply convoy access across CH-00..CH-FINAL on both map and world map. */
    if (!gGMData.state.bits.state_0 && gPlaySt.chapterIndex == GRADO_CHAPTER_CH05)
        return true;

    return GradoNative_HasConvoyAccess();
}
