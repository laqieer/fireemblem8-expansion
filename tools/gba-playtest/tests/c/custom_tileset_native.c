#include "global.h"

#include "agb_sram.h"
#include "bmmap.h"
#include "chapterdata.h"
#include "expansion_custom_tileset.h"
#include "hardware.h"
#include "m4a.h"

extern const u8 ObjectTypeAstralSanctum[];
extern const u16 MapPaletteAstralSanctum[];
extern const u8 TileConfigurationAstralSanctum[];
extern const u8 SampleSanctumMap[];

struct CustomTilesetProbe
{
    u32 phase;
    u32 unexpectedCalls;
    u32 width;
    u32 height;
    u32 terrainWall;
    u32 terrainRoof;
    u32 terrainFloor;
    u32 terrainMagic;
    u32 terrainPillar;
    u32 terrainThrone;
    u32 terrainChestFull;
    u32 terrainChestEmpty;
    u32 terrainDoor;
    u32 terrainBrace;
    u32 terrainFence;
    u32 terrainWater;
    u32 terrainStairs;
    u32 vramFirstWord;
    u32 vramTile1Word;
    u32 palDayEntry;
    u32 palFogEntry;
    u32 customSlot236NonNull;
    u32 customSlot240Null;
    u32 waterTileBeforeRefresh;
    u32 waterTileAfterRefresh;
    u32 waterTerrainAfterRefresh;
    u32 vanillaWaterTileAfterRefresh;
};

EWRAM_DATA volatile struct CustomTilesetProbe gCustomTilesetProbe;
EWRAM_DATA u8 gGenericBuffer[0x2000];
CONST_DATA struct ExtraMapInfo * gExtraMapInfo;
const struct Song gSongTable[1] = {{0}};
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_BGM1;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_BGM2;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_SE1_SYS1;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_SE2_SYS2;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_SE3_BMP1;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_SE4_BMP2;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_SE5_BMP3;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_SE6_BMP4;
EWRAM_DATA struct MusicPlayerInfo gMPlayInfo_SE7_EVT;

static u8 sFogMap[12][16];
static u8 * sFogRows[12];
static u8 sTerrainMap[16][18];
static u8 * sTerrainRows[16];

struct ROMChapterData CONST_DATA gChapterDataTable[] = {
    {
        .map = {
            .obj1Id = 236,
            .obj2Id = 0,
            .paletteId = 237,
            .tileConfigId = 238,
            .mainLayerId = 239,
            .objAnimId = 0,
            .paletteAnimId = 0,
            .changeLayerId = 0,
        },
    },
    {
        .map = {
            .obj1Id = 1,
            .obj2Id = 0,
            .paletteId = 2,
            .tileConfigId = 1,
            .mainLayerId = 4,
            .objAnimId = 0,
            .paletteAnimId = 0,
            .changeLayerId = 0,
        },
    },
};

const void * gChapterDataAssetTable[EXPANSION_CHAPTER_ASSET_VANILLA_COUNT] = { 0 };

#ifdef CUSTOM_TILESET_REGISTER_PROTOTYPE
const void * const gExpansionCustomChapterAssetTable[EXPANSION_CHAPTER_ASSET_CUSTOM_SLOTS] = {
    [0] = ObjectTypeAstralSanctum,        /* slot 236 */
    [1] = MapPaletteAstralSanctum,        /* slot 237 */
    [2] = TileConfigurationAstralSanctum, /* slot 238 */
    [3] = SampleSanctumMap,               /* slot 239 */
};
#endif

static void UnexpectedRoute(void) __attribute__((noreturn));
static void UnexpectedRoute(void)
{
    ++gCustomTilesetProbe.unexpectedCalls;
    gCustomTilesetProbe.phase = 0xEE;
    for (;;)
        ;
}

static void UnexpectedRead(const void * src, void * dst, u32 size)
{
    (void)src; (void)dst; (void)size;
    UnexpectedRoute();
}

void m4aSongNumStart(u16 song) { (void)song; UnexpectedRoute(); }
void m4aMPlayImmInit(struct MusicPlayerInfo * p) { (void)p; UnexpectedRoute(); }
void m4aMPlayPanpotControl(struct MusicPlayerInfo * p, u16 t, s8 pan) { (void)p; (void)t; (void)pan; UnexpectedRoute(); }
void (*ReadSramFast)(const void *, void *, u32) = UnexpectedRead;
const void * GetExtraMapMapReadAddr(void) { UnexpectedRoute(); }
u32 GetExtraMapMapSize(void) { UnexpectedRoute(); }
void ApplyEnabledMapChanges(void) {}
void RefreshAllLightRunes(void) {}
void ApplyWaterShadowsBmMap(void);

void AgbMain(void)
{
    unsigned int y;
    unsigned int x;
    const volatile u32 * vramTiles = (const volatile u32 *)(BG_VRAM + 0x20 * 0x400);

    gCustomTilesetProbe.phase = 1;
    gCustomTilesetProbe.customSlot236NonNull = (ExpansionChapterAsset_Get(236) != NULL) ? 1u : 0u;
    gCustomTilesetProbe.customSlot240Null = (ExpansionChapterAsset_Get(240) == NULL) ? 1u : 0u;

#ifdef CUSTOM_TILESET_REGISTER_PROTOTYPE
    gPlaySt.chapterIndex = 0;
    UnpackChapterMap(gBmMapBuffer, 0);
    InitBaseTilesBmMap();
    gCustomTilesetProbe.width = gBmMapSize.x;
    gCustomTilesetProbe.height = gBmMapSize.y;

    UnpackChapterMapGraphics(0);
    for (y = 0; y < 16; ++y)
        sTerrainRows[y] = &sTerrainMap[y][1];
    gBmMapTerrain = &sTerrainRows[2];
    RefreshTerrainBmMap();

    /* Exercise real RefreshChapterMap() -> ApplyWaterShadowsBmMap() on custom tileset (slot 238):
     * place floor left of water cell (2,4) and verify water metatile & terrain are NOT overwritten
     * with vanilla water-shadow metatiles 182/183/214/215! */
    gCustomTilesetProbe.waterTileBeforeRefresh = gBmMapBaseTiles[4][2];
    RefreshChapterMap();
    gCustomTilesetProbe.waterTileAfterRefresh = gBmMapBaseTiles[4][2];
    gCustomTilesetProbe.waterTerrainAfterRefresh = GetTrueTerrainAt(2, 4);

    /* Vanilla negative control (chapter 1, tileConfigId=1 < 236): water at (2,4) with floor
     * at both left (1,4) and top (2,3) MUST still substitute vanilla water-shadow metatile 0x358 (index 214). */
    gPlaySt.chapterIndex = 1;
    ApplyWaterShadowsBmMap();
    gCustomTilesetProbe.vanillaWaterTileAfterRefresh = gBmMapBaseTiles[4][2];

    /* Restore custom chapter 0 state for terrain and PPU framebuffer verification */
    gPlaySt.chapterIndex = 0;
    RefreshChapterMap();

    gCustomTilesetProbe.terrainRoof       = GetTrueTerrainAt(0, 0);
    gCustomTilesetProbe.terrainWall       = GetTrueTerrainAt(1, 1);
    gCustomTilesetProbe.terrainBrace      = GetTrueTerrainAt(1, 2);
    gCustomTilesetProbe.terrainChestFull  = GetTrueTerrainAt(3, 2);
    gCustomTilesetProbe.terrainFloor      = GetTrueTerrainAt(4, 2);
    gCustomTilesetProbe.terrainMagic      = GetTrueTerrainAt(6, 2);
    gCustomTilesetProbe.terrainThrone     = GetTrueTerrainAt(7, 2);
    gCustomTilesetProbe.terrainChestEmpty = GetTrueTerrainAt(11, 2);
    gCustomTilesetProbe.terrainPillar     = GetTrueTerrainAt(4, 3);
    gCustomTilesetProbe.terrainWater      = GetTrueTerrainAt(2, 4);
    gCustomTilesetProbe.terrainFence      = GetTrueTerrainAt(5, 5);
    gCustomTilesetProbe.terrainStairs     = GetTrueTerrainAt(1, 8);
    gCustomTilesetProbe.terrainDoor       = GetTrueTerrainAt(7, 10);

    gCustomTilesetProbe.vramFirstWord = vramTiles[0];
    gCustomTilesetProbe.vramTile1Word = vramTiles[8]; /* first 4 bytes of tile 1 */
    gCustomTilesetProbe.palDayEntry   = gPaletteBuffer[6 * 16 + 1];
    gCustomTilesetProbe.palFogEntry   = gPaletteBuffer[11 * 16 + 1];

    /* Render real GBA BG2 tilemap and flush hardware VRAM/PLTT for PPU framebuffer probes */
    for (y = 0; y < 12; ++y)
    {
        sFogRows[y] = sFogMap[y];
        for (x = 0; x < 16; ++x)
#ifdef CUSTOM_TILESET_FOG_VIEW
            sFogMap[y][x] = 0; /* fog-of-war palette banks 11..15 */
#else
            sFogMap[y][x] = 1; /* daylight palette banks 6..10 */
#endif
    }
    gBmMapFog = sFogRows;
    gBmSt.camera.x = 0;
    gBmSt.camera.y = 0;
    SetBackgroundMapDataOffset(2, 0xF000);
    SetBackgroundScreenSize(2, 0);
    BG_SetColorBpp(2, 4);
    SetDispEnable(0, 0, 1, 0, 0);
    RenderBmMapOnBg2();
    FlushBackgrounds();
    FlushLCDControl();
#endif

    gCustomTilesetProbe.phase = 2;
    for (;;)
        ;
}
