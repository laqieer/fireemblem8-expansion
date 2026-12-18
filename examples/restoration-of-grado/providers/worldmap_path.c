#include "global.h"

#include "worldmap.h"
#include "../include/grado_roster.h"

#define GetBattleMapKind GradoNative_GetBattleMapKind
#include "../../../src/worldmap_path.c"
#undef GetBattleMapKind

/* Restoration of Grado advances directly chapter-to-chapter via MNC2 without
 * stock FE8 world-map node clears, so authored Grado chapters (CH-00..CH-12)
 * always run as BATTLEMAP_KIND_STORY rather than falling through to stock
 * world-map skirmishes on real ARM7TDMI hardware. */
u32 GetBattleMapKind(void)
{
    if (gPlaySt.chapterIndex <= GRADO_CHAPTER_CH12)
        return BATTLEMAP_KIND_STORY;

    return GradoNative_GetBattleMapKind();
}
