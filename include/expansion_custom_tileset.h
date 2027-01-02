#ifndef GUARD_EXPANSION_CUSTOM_TILESET_H
#define GUARD_EXPANSION_CUSTOM_TILESET_H

/*
 * Generic modern-framework chapter-asset extension seam for brand-new custom
 * map tilesets (issue #709).
 *
 * Vanilla gChapterDataAssetTable[] (src/data/data_8B363C.c) holds 236 entries
 * (indices 0..235). Because struct ChapterMap stores u8 asset IDs (0..255),
 * slots 236..255 (20 entries) are available for brand-new custom ObjectType,
 * MapPalette, TileConfiguration, TileAnimations, and Map payloads without
 * changing struct ChapterMap's ABI, touching src/data/data_8B363C.c, or
 * affecting the archival agbcc build.
 *
 * Projects override src/data/expansion_custom_tileset_data.c via
 * FE8_PROJECT_CODE_REPLACEMENTS to populate slots 236..255. Default
 * FE8_PROJECT=default keeps all 20 custom slots NULL.
 */

#include "chapterdata.h"

#define EXPANSION_CHAPTER_ASSET_VANILLA_COUNT 236
#define EXPANSION_CHAPTER_ASSET_CUSTOM_BASE   236
#define EXPANSION_CHAPTER_ASSET_CUSTOM_SLOTS  20
#define EXPANSION_CHAPTER_ASSET_MAX           (EXPANSION_CHAPTER_ASSET_CUSTOM_BASE + EXPANSION_CHAPTER_ASSET_CUSTOM_SLOTS)

extern const void * const
    gExpansionCustomChapterAssetTable[EXPANSION_CHAPTER_ASSET_CUSTOM_SLOTS];

#if defined(__GNUC__) && !defined(EXPANSION_CUSTOM_TILESET_IMPL)
#define EXPANSION_CUSTOM_TILESET_WEAK __attribute__((weak))
#else
#define EXPANSION_CUSTOM_TILESET_WEAK
#endif

const void * ExpansionCustomTileset_GetChapterAsset(unsigned assetId)
    EXPANSION_CUSTOM_TILESET_WEAK;

#undef EXPANSION_CUSTOM_TILESET_WEAK

#ifndef EXPANSION_CUSTOM_TILESET_IMPL
static inline const void * ExpansionChapterAsset_Get(unsigned assetId)
{
    if (assetId < EXPANSION_CHAPTER_ASSET_VANILLA_COUNT)
        return gChapterDataAssetTable[assetId];

    if (ExpansionCustomTileset_GetChapterAsset != NULL)
        return ExpansionCustomTileset_GetChapterAsset(assetId);

    return NULL;
}
#endif /* !EXPANSION_CUSTOM_TILESET_IMPL */

#endif /* GUARD_EXPANSION_CUSTOM_TILESET_H */
