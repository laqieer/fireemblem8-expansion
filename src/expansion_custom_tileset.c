#include "global.h"

#ifdef MODERN
#define EXPANSION_CUSTOM_TILESET_IMPL
#include "expansion_custom_tileset.h"

typedef char ExpansionCustomTilesetCapacityCheck[
    (EXPANSION_CHAPTER_ASSET_CUSTOM_BASE == 236 && EXPANSION_CHAPTER_ASSET_MAX == 256) ? 1 : -1
];

const void * ExpansionCustomTileset_GetChapterAsset(unsigned assetId)
{
    if (assetId < EXPANSION_CHAPTER_ASSET_VANILLA_COUNT)
        return gChapterDataAssetTable[assetId];

    if (assetId >= EXPANSION_CHAPTER_ASSET_MAX)
        return NULL;

    return gExpansionCustomChapterAssetTable[assetId - EXPANSION_CHAPTER_ASSET_CUSTOM_BASE];
}
#else
typedef int ExpansionCustomTileset_ArchivalEmptyTu;
#endif /* MODERN */
