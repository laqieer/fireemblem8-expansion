#include "global.h"

#include <stdio.h>
#include <string.h>

#include "bmmap.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "constants/msg.h"
#include "fontgrp.h"
#include "hardware.h"
#include "player_interface.h"

struct DrawCall
{
    struct Text * text;
    int x;
    int colorId;
    const char * str;
};

static int sFailures;
static struct DrawCall sDraws[16];
static int sDrawCount;

static struct ROMChapterData sChapterData;
static const char * sGoalStr;
static const char * sLastTurnStr;
static const char * sUnitNameStr;
static const char * sTerrainNameStr;
static int sGoalPixelLen;
static int sLastTurnPixelLen;
static int sUnitNamePixelLen;
static int sTerrainPixelLen;

struct PlaySt gPlaySt;
struct BmSt gBmSt;
u16 gUiTmScratchA[0x400];
u16 gUiTmScratchB[0x400];
u16 gBG0TilemapBuffer[0x400];
u16 gBG1TilemapBuffer[0x400];
static u8 sTerrainRow[64];
static u8 * sTerrainRows[64];
u8 ** gBmMapTerrain = sTerrainRows;
CONST_DATA s8 TerrainTable_MovCost_BerserkerNormal[64] = { 0 };
CONST_DATA s8 TerrainTable_Def_Common[64] = { 0 };
CONST_DATA s8 TerrainTable_Avo_Common[64] = { 0 };
char gNumberStr[9];
u16 Tsa_TerrainMapUi_Labels[4] = { 0 };
u16 Tsa_TerrainMapUi_ObstacleLabels[4] = { 0 };
u16 Tsa_TerrainMapUi_ObstacleFullHp[4] = { 0 };
u16 gTSA_MinimugBox[4] = { 0 };
u16 gTSA_TerrainBox[4] = { 0 };
u16 gTSA_TerrainBox_Ballistae[4] = { 0 };
u16 gTsa_UnitBurstMapUiMiddle[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopLeftTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopCenterTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopRightTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiTopFlat[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomLeftTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomCenterTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomRightTail[4] = { 0 };
u16 gTsa_UnitBurstMapUiBottomFlat[4] = { 0 };
u16 gPal_PlayerInterface_Blue[16] = { 0 };
u16 gPal_PlayerInterface_Red[16] = { 0 };
u16 gPal_PlayerInterface_Green[16] = { 0 };
u16 gPaletteBuffer[0x200] = { 0 };
u16 gObject_8x8[4] = { 0 };
u8 gGfx_StatusText[0x600];

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

static void ResetDraws(void)
{
    memset(sDraws, 0, sizeof(sDraws));
    sDrawCount = 0;
}

void InitText(struct Text * th, int tileWidth)
{
    memset(th, 0, sizeof(*th));
    th->tile_width = (u8)tileWidth;
}

void ClearText(struct Text * th)
{
    th->x = 0;
}

void StartGreenText(ProcPtr parent)
{
    (void)parent;
}

int GetBattleMapKind(void)
{
    return BATTLEMAP_KIND_STORY;
}

const struct ROMChapterData * GetROMChapterStruct(unsigned chIndex)
{
    (void)chIndex;
    return &sChapterData;
}

char * GetStringFromIndex(int index)
{
    if (index == 0x2001)
        return (char *)sGoalStr;
    if (index == MSG_1C3)
        return (char *)sLastTurnStr;
    if (index == 0x2002)
        return (char *)sUnitNameStr;
    return (char *)"";
}

char * GetTerrainName(int terrainId)
{
    (void)terrainId;
    return (char *)sTerrainNameStr;
}

int GetStringTextLen(const char * str)
{
    if (str == sGoalStr)
        return sGoalPixelLen;
    if (str == sLastTurnStr)
        return sLastTurnPixelLen;
    if (str == sUnitNameStr)
        return sUnitNamePixelLen;
    if (str == sTerrainNameStr)
        return sTerrainPixelLen;
    return 0;
}

int GetStringTextCenteredPos(int x, const char * str)
{
    return (x - GetStringTextLen(str)) / 2;
}

void Text_SetParams(struct Text * th, int x, int colorId)
{
    th->x = (u8)x;
    th->colorId = (u8)colorId;
    if (sDrawCount < 16)
    {
        sDraws[sDrawCount].text = th;
        sDraws[sDrawCount].x = x;
        sDraws[sDrawCount].colorId = colorId;
        sDraws[sDrawCount].str = NULL;
        sDrawCount++;
    }
}

void Text_DrawString(struct Text * th, const char * str)
{
    if (sDrawCount > 0 && sDraws[sDrawCount - 1].text == th && sDraws[sDrawCount - 1].str == NULL)
        sDraws[sDrawCount - 1].str = str;
}

void Text_InsertDrawString(struct Text * th, int x, int colorId, const char * str)
{
    th->x = (u8)x;
    th->colorId = (u8)colorId;
    if (sDrawCount < 16)
    {
        sDraws[sDrawCount].text = th;
        sDraws[sDrawCount].x = x;
        sDraws[sDrawCount].colorId = colorId;
        sDraws[sDrawCount].str = str;
        sDrawCount++;
    }
}

void Text_InsertDrawNumberOrBlank(struct Text * th, int x, int colorId, int n)
{
    (void)th;
    (void)x;
    (void)colorId;
    (void)n;
}

void PutText(struct Text * th, u16 * tm)
{
    (void)th;
    (void)tm;
}

void CpuFastSet(const void * src, void * dst, u32 mode)
{
    (void)src;
    (void)dst;
    (void)mode;
}

void TileMap_FillRect(u16 * tm, int width, int height, int tileref)
{
    (void)tm;
    (void)width;
    (void)height;
    (void)tileref;
}

void CallARM_FillTileRect(u16 * tm, const void * tsa, int tileref)
{
    (void)tm;
    (void)tsa;
    (void)tileref;
}

int GetUnitMiniPortraitId(struct Unit * unit)
{
    (void)unit;
    return 0;
}

void PutFaceChibi(int fid, u16 * tm, int chr, int pal, s8 flipped)
{
    (void)fid;
    (void)tm;
    (void)chr;
    (void)pal;
    (void)flipped;
}

void BG_EnableSyncByMask(int bg)
{
    (void)bg;
}

int CountUnitsByFaction(int faction)
{
    (void)faction;
    return 3;
}

void StoreNumberStringToSmallBuffer(int number)
{
    (void)number;
}

void PutDigits(u16 * tm, const char * str, int tileref, int maxDigits)
{
    (void)tm;
    (void)str;
    (void)tileref;
    (void)maxDigits;
}

void ApplyPaletteExt(const void * data, int startOffset, int size)
{
    (void)data;
    (void)startOffset;
    (void)size;
}

void CopyToPaletteBuffer(const void * src, int offset, int size)
{
    (void)src;
    (void)offset;
    (void)size;
}

int GetUnitCurrentHp(struct Unit * unit)
{
    (void)unit;
    return 10;
}

int GetUnitMaxHp(struct Unit * unit)
{
    (void)unit;
    return 20;
}

int Div(int a, int b)
{
    return b != 0 ? (a / b) : 0;
}

void Nop_Bmmap_0(void)
{
}

int GetObstacleHpAt(int x, int y)
{
    (void)x;
    (void)y;
    return 0;
}

void StoreNumberStringOrDashesToSmallBuffer(int number)
{
    (void)number;
}

void CallARM_PushToSecondaryOAM(int x, int y, const u16 * obj, int oam2)
{
    (void)x;
    (void)y;
    (void)obj;
    (void)oam2;
}

int main(void)
{
    struct PlayerInterfaceProc proc;
    struct CharacterData charData;
    struct Unit unit;
    int i;

    for (i = 0; i < 64; i++)
        sTerrainRows[i] = sTerrainRow;

    memset(&sChapterData, 0, sizeof(sChapterData));
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));

    /* 1. Fitting goal text (52px inside 64px box): centered at x = (64 - 52) / 2 = 6. */
    sChapterData.goalWindowTextId = 0x2001;
    sChapterData.goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS;
    sGoalStr = "Defeat boss";
    sGoalPixelLen = 52;
    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    GoalDisplay_Init(&proc);
    CHECK(sDrawCount == 1);
    CHECK(sDraws[0].text == &proc.texts[0]);
    CHECK(sDraws[0].x == 6);
    CHECK(proc.texts[0].x == 6);

    /* 2. Exact-fit 64px goal text: centered at x = 0. */
    sGoalStr = "Seal the Dream";
    sGoalPixelLen = 64;
    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    GoalDisplay_Init(&proc);
    CHECK(sDrawCount == 1);
    CHECK(sDraws[0].x == 0);
    CHECK(proc.texts[0].x == 0);

    /* 3. Oversized 82px goal text (GetStringTextCenteredPos(64) == -9). */
    sGoalStr = "Defeat the captain";
    sGoalPixelLen = 82;
    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    GoalDisplay_Init(&proc);
    CHECK(sDrawCount == 1);
#ifdef MODERN
    CHECK(sDraws[0].x == 0);
    CHECK(proc.texts[0].x == 0);
#else
    CHECK(sDraws[0].x == -9);
    CHECK(proc.texts[0].x == (u8)(-9));
#endif

    /* 4. GOAL_TYPE_DEFENSE last-turn second line (texts[1]): fitting vs oversized. */
    sChapterData.goalWindowDataType = GOAL_TYPE_DEFENSE;
    sChapterData.goalWindowEndTurnNumber = 9;
    gPlaySt.chapterTurnNumber = 8;
    sGoalStr = "Escort envoy";
    sGoalPixelLen = 57;
    sLastTurnStr = "Last Turn";
    sLastTurnPixelLen = 44;
    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    GoalDisplay_Init(&proc);
    CHECK(sDrawCount == 2);
    CHECK(sDraws[0].x == 3);
    CHECK(sDraws[1].text == &proc.texts[1]);
    CHECK(sDraws[1].x == 10);

    sLastTurnStr = "Final Defense Turn";
    sLastTurnPixelLen = 80;
    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    GoalDisplay_Init(&proc);
    CHECK(sDrawCount == 2);
    CHECK(sDraws[1].text == &proc.texts[1]);
#ifdef MODERN
    CHECK(sDraws[1].x == 0);
    CHECK(proc.texts[1].x == 0);
#else
    CHECK(sDraws[1].x == -8);
    CHECK(proc.texts[1].x == (u8)(-8));
#endif

    /* 5. Minimug, Burst, and Terrain centered-text call sites in player_interface.c. */
    memset(&charData, 0, sizeof(charData));
    memset(&unit, 0, sizeof(unit));
    charData.nameTextId = 0x2002;
    unit.pCharacterData = &charData;
    unit.statusIndex = UNIT_STATUS_NONE;
    sUnitNameStr = "VeryLongUnitName";
    sUnitNamePixelLen = 76;
    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    DrawUnitMapUi(&proc, &unit);
    CHECK(sDrawCount == 1);
#ifdef MODERN
    CHECK(sDraws[0].x == 0);
#else
    CHECK(sDraws[0].x == -10);
#endif

    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    DrawUnitBurstMapUi(&proc, &unit);
    CHECK(sDrawCount == 1);
#ifdef MODERN
    CHECK(sDraws[0].x == 0);
#else
    CHECK(sDraws[0].x == -10);
#endif

    sTerrainNameStr = "WideTerrain";
    sTerrainPixelLen = 58;
    memset(&proc, 0, sizeof(proc));
    ResetDraws();
    DrawTerrainDisplayWindow(&proc);
    CHECK(sDrawCount == 1);
#ifdef MODERN
    CHECK(sDraws[0].x == 0);
#else
    CHECK(sDraws[0].x == -9);
#endif

    if (sFailures != 0)
    {
        printf("goal_display_clamp_host_test: %d failure(s)\n", sFailures);
        return 1;
    }

    printf("goal_display_clamp_host_test: ok\n");
    return 0;
}
