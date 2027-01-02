#include "global.h"

#ifdef MODERN
#include "expansion_custom_tileset.h"

/* Default framework custom chapter-asset extension table (slots 236..255):
 * all NULL so FE8_PROJECT=default preserves vanilla chapter asset resolution.
 * Projects override this unit via FE8_PROJECT_CODE_REPLACEMENTS to register
 * brand-new ObjectType, MapPalette, TileConfiguration, TileAnimations, and Map
 * symbols authored with scripts/assets/custom_tileset.py. */
const void * const
    gExpansionCustomChapterAssetTable[EXPANSION_CHAPTER_ASSET_CUSTOM_SLOTS] = {
    NULL,
};
#else
typedef int ExpansionCustomTilesetData_ArchivalEmptyTu;
#endif /* MODERN */
