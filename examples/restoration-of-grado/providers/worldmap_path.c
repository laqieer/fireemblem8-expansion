#include "global.h"
#include "bm.h"
#include "worldmap.h"
#include "../include/grado_roster.h"

#define GetBattleMapKind GradoNative_GetBattleMapKind
#include "../../../src/worldmap_path.c"
#undef GetBattleMapKind

/* All 22 linear Restoration of Grado campaign chapters (CH-00..CH-FINAL, indices 0..21)
 * are authored story chapters traversed via MNC2 without vanilla World Map skirmish nodes. */
u32 GetBattleMapKind(void)
{
    if ((unsigned)gPlaySt.chapterIndex <= GRADO_CHAPTER_CHFINAL)
        return BATTLEMAP_KIND_STORY;
    return GradoNative_GetBattleMapKind();
}
