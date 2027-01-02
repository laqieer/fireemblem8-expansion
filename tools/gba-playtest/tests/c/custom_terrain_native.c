#include "global.h"

#include "agb_sram.h"
#include "bmidoten.h"
#include "bmmap.h"
#include "chapterdata.h"
#include "expansion_custom_terrain.h"
#include "hardware.h"
#include "m4a.h"

extern const u8 CustomTerrainMapCH05[];
extern const u8 CustomTerrainTileConfig10[];
extern u8 gStatGainSimUnit[];

struct CustomTerrainNativeProbe
{
    u32 phase;
    u32 unexpectedCalls;
    u32 width;
    u32 height;
    u32 terrainBookshelf;
    u32 terrainDesk;
    u32 terrainFloor;
    u32 terrainPillar;
    u32 movCommonBookshelf;
    u32 movCommonDesk;
    u32 movHorseBookshelf;
    u32 movHorseDesk;
    u32 movFlyBookshelf;
    u32 movFlyDesk;
    s32 avoCommonDesk;
    s32 defCommonDesk;
    s32 resCommonDesk;
    s32 avoFlyDesk;
    s32 defFlyDesk;
    s32 resFlyDesk;
    u32 nameMsgBookshelf;
    u32 nameMsgDesk;
    u32 banimFallbackBookshelf;
    u32 banimFallbackDesk;
    u32 healAmountCustom2;
    u32 healsStatusCustom2;
    u32 healRecoveredHp;
    u32 iwramGuardIntact;
};

EWRAM_DATA volatile struct CustomTerrainNativeProbe gCustomTerrainProbe;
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

static u32 sMaps[3][96];
static u8 * sMapRows[3][16];

struct ROMChapterData CONST_DATA gChapterDataTable[] = {
    {.map = {.obj1Id = 0, .paletteId = 0, .tileConfigId = 123, .mainLayerId = 27}},
};

const void * gChapterDataAssetTable[124] = {
    [27] = CustomTerrainMapCH05,
    [123] = CustomTerrainTileConfig10,
};

static void UnexpectedRoute(void) __attribute__((noreturn));

static void UnexpectedRoute(void)
{
    ++gCustomTerrainProbe.unexpectedCalls;
    gCustomTerrainProbe.phase = 0xEE;
    for (;;)
        ;
}

static void UnexpectedRead(const void * source, void * destination, u32 size)
{
    (void)source;
    (void)destination;
    (void)size;
    UnexpectedRoute();
}

void m4aSongNumStart(u16 song) { (void)song; UnexpectedRoute(); }
void m4aMPlayImmInit(struct MusicPlayerInfo * player) { (void)player; UnexpectedRoute(); }
void m4aMPlayPanpotControl(struct MusicPlayerInfo * player, u16 tracks, s8 pan)
{
    (void)player;
    (void)tracks;
    (void)pan;
    UnexpectedRoute();
}

void (*ReadSramFast)(const void *, void *, u32) = UnexpectedRead;

const void * GetExtraMapMapReadAddr(void) { UnexpectedRoute(); }
u32 GetExtraMapMapSize(void) { UnexpectedRoute(); }

void AgbMain(void)
{
    unsigned int grid;
    unsigned int x;
    unsigned int y;
    u32 guardOk = 1;

    gCustomTerrainProbe.phase = 1;
    StoreRoutinesToIRAM();

    /* Stamp sentinel bytes right at gStatGainSimUnit (0x03004C00, immediately after
     * gWorkingTerrainMoveCosts's 0x50-byte slot at 0x03004BB0..0x03004BFF) to prove
     * custom terrain fill + asm/arm.s MapFloodCoreStep never overflow IWRAM. */
    for (x = 0; x < 16; ++x)
        gStatGainSimUnit[x] = (u8)(0xC0u + x);

    UnpackChapterMap(gBmMapBuffer, 0);
    InitBaseTilesBmMap();
    gCustomTerrainProbe.width = gBmMapSize.x;
    gCustomTerrainProbe.height = gBmMapSize.y;
    if (gBmMapSize.x != 17 || gBmMapSize.y != 12)
        UnexpectedRoute();

    for (grid = 0; grid < 3; ++grid)
        for (y = 0; y < 16; ++y)
            sMapRows[grid][y] = (u8 *)sMaps[grid] + y * 20;

    gBmMapTerrain = sMapRows[0] + 2;
    gBmMapMovement = sMapRows[1] + 2;
    gBmMapUnit = sMapRows[2] + 2;
    BmMapFill(gBmMapUnit, 0);
    BmMapFill(gBmMapTerrain, 0);

    for (y = 0; y < 12; ++y)
        for (x = 0; x < 17; ++x)
            gBmMapTerrain[y][x] = GetTrueTerrainAt(x, y);

    gCustomTerrainProbe.terrainBookshelf = gBmMapTerrain[1][1];
    gCustomTerrainProbe.terrainDesk = gBmMapTerrain[3][2];
    gCustomTerrainProbe.terrainFloor = gBmMapTerrain[4][2];
    gCustomTerrainProbe.terrainPillar = gBmMapTerrain[5][4];

    /* Run real ARM7TDMI asm/arm.s MapFloodCoreStep starting at (2, 4) — directly south of
     * Study Desk (2, 3) and near Bookshelf (1, 1) — for CommonT1, HorseT1, and Fly! */
    GenerateExtendedMovementMap(2, 4, TerrainTable_MovCost_CommonT1Normal);
    gCustomTerrainProbe.movCommonBookshelf = gBmMapMovement[1][1];
    gCustomTerrainProbe.movCommonDesk = gBmMapMovement[3][2];

    GenerateExtendedMovementMap(2, 4, TerrainTable_MovCost_HorseT1Normal);
    gCustomTerrainProbe.movHorseBookshelf = gBmMapMovement[1][1];
    gCustomTerrainProbe.movHorseDesk = gBmMapMovement[3][2];

    GenerateExtendedMovementMap(2, 4, TerrainTable_MovCost_FlyNormal);
    gCustomTerrainProbe.movFlyBookshelf = gBmMapMovement[1][1];
    gCustomTerrainProbe.movFlyDesk = gBmMapMovement[3][2];

    gCustomTerrainProbe.avoCommonDesk =
        ExpansionTerrain_GetAvoid(TerrainTable_Avo_Common, TERRAIN_CUSTOM_1);
    gCustomTerrainProbe.defCommonDesk =
        ExpansionTerrain_GetDefense(TerrainTable_Def_Common, TERRAIN_CUSTOM_1);
    gCustomTerrainProbe.resCommonDesk =
        ExpansionTerrain_GetResistance(TerrainTable_Res_Common, TERRAIN_CUSTOM_1);
    gCustomTerrainProbe.avoFlyDesk =
        ExpansionTerrain_GetAvoid(TerrainTable_Avo_Fly, TERRAIN_CUSTOM_1);
    gCustomTerrainProbe.defFlyDesk =
        ExpansionTerrain_GetDefense(TerrainTable_Def_Fly, TERRAIN_CUSTOM_1);
    gCustomTerrainProbe.resFlyDesk =
        ExpansionTerrain_GetResistance(TerrainTable_Res_Fly, TERRAIN_CUSTOM_1);

    gCustomTerrainProbe.nameMsgBookshelf = ExpansionTerrain_GetNameMsgId(TERRAIN_CUSTOM_0);
    gCustomTerrainProbe.nameMsgDesk = ExpansionTerrain_GetNameMsgId(TERRAIN_CUSTOM_1);
    gCustomTerrainProbe.banimFallbackBookshelf =
        ExpansionTerrain_GetBanimFallbackTerrain(TERRAIN_CUSTOM_0);
    gCustomTerrainProbe.banimFallbackDesk =
        ExpansionTerrain_GetBanimFallbackTerrain(TERRAIN_CUSTOM_1);

    /* Query real compiled src/bmmap.c::GetTerrainHealAmount / GetTerrainHealsStatus
     * (exact production callees of src/bmtarget.c::MakeTerrainHealTargetList). */
    {
        int healPct = GetTerrainHealAmount(TERRAIN_CUSTOM_2);
        int healsStatus = GetTerrainHealsStatus(TERRAIN_CUSTOM_2);
        int maxHp = 40;
        int curHp = 25;

        gCustomTerrainProbe.healAmountCustom2 = (u32)healPct;
        gCustomTerrainProbe.healsStatusCustom2 = (u32)healsStatus;
        if (healPct > 0 && curHp < maxHp)
            curHp += (healPct * maxHp) / 100;
        gCustomTerrainProbe.healRecoveredHp = (u32)curHp;
    }

    for (x = 0; x < 16; ++x)
    {
        if (gStatGainSimUnit[x] != (u8)(0xC0u + x))
            guardOk = 0;
    }
    gCustomTerrainProbe.iwramGuardIntact = guardOk;
    gCustomTerrainProbe.phase = 2;

    for (;;)
        ;
}
