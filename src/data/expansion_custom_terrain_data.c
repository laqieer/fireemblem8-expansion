#include "global.h"

#ifdef MODERN
#include "expansion_custom_terrain.h"

/* Default framework custom terrain table: all 15 slots inactive so
 * FE8_PROJECT=default preserves vanilla terrain semantics identically.
 * Downstream projects override this translation unit via
 * FE8_PROJECT_CODE_REPLACEMENTS in project.mk. */
const u8 gExpansionCustomTerrainAnyActive = 0;

const struct ExpansionCustomTerrainDef
    gExpansionCustomTerrainTable[EXPANSION_TERRAIN_CUSTOM_SLOTS] = {
    { 0 },
};
#else
typedef int ExpansionCustomTerrainData_ArchivalEmptyTu;
#endif /* MODERN */
