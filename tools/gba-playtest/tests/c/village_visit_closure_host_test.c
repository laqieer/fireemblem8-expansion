#include "global.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bm.h"
#include "bmmind.h"
#include "bmtrick.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "worldmap.h"
#include "constants/event-flags.h"

int EvCheck06_VILL(struct EventInfo * info);

struct PlaySt gPlaySt;
struct ActionData gActionData;
struct Unit * gActiveUnit = NULL;
struct GMapData gGMData;
u8 gPermanentFlagBits[0x19];
u8 gChapterFlagBits[0x05];
struct ActiveEventRegistry gActiveEventRegistry;

static u8 sBmMapUnitRows[16][24];
static u8 * sBmMapUnitPtrs[16];
u8 ** gBmMapUnit = sBmMapUnitPtrs;

static struct CharacterData sTestChar = { .number = 0x12 };
static struct Unit sTestUnit = { .pCharacterData = &sTestChar };

static int sCallEventCount = 0;
static uintptr_t sLastEventPtr = 0;
static int sTileChangeCount = 0;
static int sLastTileChangeId = -1;

void CpuSet(const void * src, void * dst, u32 mode)
{
    u32 count = mode & 0x1FFFFFu;
    u32 i;
    if (mode & (1u << 26)) {
        const u32 * s32 = (const u32 *)src;
        u32 * d32 = (u32 *)dst;
        for (i = 0; i < count; i++)
            d32[i] = (mode & (1u << 24)) ? s32[0] : s32[i];
    } else {
        const u16 * s16 = (const u16 *)src;
        u16 * d16 = (u16 *)dst;
        for (i = 0; i < count; i++)
            d16[i] = (mode & (1u << 24)) ? s16[0] : s16[i];
    }
}
void CpuFastSet(const void * src, void * dst, u32 mode)
{
    CpuSet(src, dst, mode | (1u << 26));
}

u32 GetBattleMapKind(void) { return BATTLEMAP_KIND_STORY; }
void RefreshAllies(void) {}
void CallEvent(const u16 * events, u8 execType)
{
    (void)execType;
    sCallEventCount++;
    sLastEventPtr = (uintptr_t)events;
}
void CallTileChangeEvent(u16 id)
{
    sTileChangeCount++;
    sLastTileChangeId = (int)id;
}
int GetMapChangeIdAt(int x, int y)
{
    /* Mirrors sGradoCh06MapChanges:
     *   0 = north pillage ruins (4..6, 1..2)
     *   1 = south pillage ruins (12..14, 9..10)
     *   2 = north village closed (5, 2)
     *   3 = south village closed (13, 10) */
    if (x == 5 && y == 2) return 2;
    if (x == 13 && y == 10) return 3;
    if (x >= 4 && x <= 6 && y >= 1 && y <= 2) return 0;
    if (x >= 12 && x <= 14 && y >= 9 && y <= 10) return 1;
    return -1;
}

/* Pack a 12-byte GBA EvCheck05/06 record into a 3-EventListScr slot (compatible
 * with both 32-bit ARM and 64-bit host EventListScr stride in SearchAvailableEvent). */
struct HostLocEntry {
    u32 unk0;
    u32 script;
    u8 x;
    u8 y;
    u16 cmdId;
    u8 pad[3 * sizeof(EventListScr) - 12];
};

static struct HostLocEntry sLocEntries[8];
static struct ChapterEventGroup sTestEventGroup;

const struct ChapterEventGroup * GetChapterEventDataPointer(unsigned chIndex)
{
    (void)chIndex;
    return &sTestEventGroup;
}

static void SetLocEntry(int idx, u16 cmd, u16 flag, u32 script, u8 x, u8 y, u16 tileCmd)
{
    memset(&sLocEntries[idx], 0, sizeof(sLocEntries[idx]));
    sLocEntries[idx].unk0 = (u32)cmd | ((u32)flag << 16);
    sLocEntries[idx].script = script;
    sLocEntries[idx].x = x;
    sLocEntries[idx].y = y;
    sLocEntries[idx].cmdId = tileCmd;
}

static void Fail(const char * msg, int line)
{
    fprintf(stderr, "FAIL (line %d): %s\n", line, msg);
    exit(1);
}

#define EXPECT(cond) do { if (!(cond)) Fail(#cond, __LINE__); } while (0)

int main(void)
{
    int y;
    struct EventInfo info;

    for (y = 0; y < 16; y++)
        sBmMapUnitPtrs[y] = sBmMapUnitRows[y];
    ResetChapterFlags();
    gActiveUnit = &sTestUnit;

    /* Mirrors CH-06 locationBasedEvents:
     *   Seize(17, 6)
     *   Village(EVFLAG_TMP(20), 0x08001001, 5, 2) -> VILL(5,2) + LOCA(5,1, TILE_COMMAND_20)
     *   Village(EVFLAG_TMP(21), 0x08001002, 13, 10) -> VILL(13,10) + LOCA(13,9, TILE_COMMAND_20)
     *   House(EVFLAG_TMP(22),   0x08001003, 8, 5) -> LOCA(8,5, TILE_COMMAND_VISIT)
     *   END_MAIN */
    SetLocEntry(0, EVT_LIST_CMD_LOCA, EVFLAG_WIN,     EVENT_NOSCRIPT, 17, 6,  TILE_COMMAND_SEIZE);
    SetLocEntry(1, EVT_LIST_CMD_VILL, EVFLAG_TMP(20), 0x08001001u,     5, 2,  TILE_COMMAND_VISIT);
    SetLocEntry(2, EVT_LIST_CMD_LOCA, EVFLAG_TMP(20), EVENT_NOSCRIPT,  5, 1,  TILE_COMMAND_20);
    SetLocEntry(3, EVT_LIST_CMD_VILL, EVFLAG_TMP(21), 0x08001002u,    13, 10, TILE_COMMAND_VISIT);
    SetLocEntry(4, EVT_LIST_CMD_LOCA, EVFLAG_TMP(21), EVENT_NOSCRIPT, 13, 9,  TILE_COMMAND_20);
    SetLocEntry(5, EVT_LIST_CMD_LOCA, EVFLAG_TMP(22), 0x08001003u,     8, 5,  TILE_COMMAND_VISIT);
    SetLocEntry(6, EVT_LIST_CMD_END,  0,              0,               0, 0,  0);
    sTestEventGroup.locationBasedEvents = (const void *)sLocEntries;

    /* 1. Direct EvCheck06_VILL contract: match returns 1 with givenMoney == 3; mismatch returns 0. */
    memset(&info, 0, sizeof(info));
    info.listScript = (const EventListScr *)&sLocEntries[1];
    info.xPos = 5;
    info.yPos = 2;
    EXPECT(EvCheck06_VILL(&info) == 1);
    EXPECT(info.givenMoney == 3u);
    EXPECT(info.script == 0x08001001u);
    EXPECT(info.commandId == TILE_COMMAND_VISIT);

    memset(&info, 0, sizeof(info));
    info.listScript = (const EventListScr *)&sLocEntries[1];
    info.xPos = 9;
    info.yPos = 9;
    EXPECT(EvCheck06_VILL(&info) == 0);
    EXPECT(info.givenMoney == 0u);
    EXPECT(info.script == 0u);

    /* 2. SearchAvailableEvent stops at VILL(5, 2) preserving givenMoney == 3 (not wiped by LOCA(5, 1)). */
    memset(&info, 0, sizeof(info));
    info.listScript = (const EventListScr *)sLocEntries;
    info.xPos = 5;
    info.yPos = 2;
    EXPECT(SearchAvailableEvent(&info) == &info);
    EXPECT(info.script == 0x08001001u);
    EXPECT(info.commandId == TILE_COMMAND_VISIT);
    EXPECT(info.givenMoney == 3u);

    /* 3. StartAvailableTileEvent visits North Village (5, 2) -> runs script AND closes village (id 2). */
    sCallEventCount = 0;
    sTileChangeCount = 0;
    sLastTileChangeId = -1;
    StartAvailableTileEvent(5, 2);
    EXPECT(sCallEventCount == 1);
    EXPECT(sLastEventPtr == 0x08001001u);
    EXPECT(CheckFlag(EVFLAG_TMP(20)));
    EXPECT(sTileChangeCount == 1);
    EXPECT(sLastTileChangeId == 2);

    /* 4. Re-visiting closed North Village (5, 2) is a no-op (flag already set). */
    StartAvailableTileEvent(5, 2);
    EXPECT(sCallEventCount == 1);
    EXPECT(sTileChangeCount == 1);

    /* 5. Visiting South Village (13, 10) -> runs script AND closes village (id 3). */
    StartAvailableTileEvent(13, 10);
    EXPECT(sCallEventCount == 2);
    EXPECT(sLastEventPtr == 0x08001002u);
    EXPECT(CheckFlag(EVFLAG_TMP(21)));
    EXPECT(sTileChangeCount == 2);
    EXPECT(sLastTileChangeId == 3);

    /* 6. Pillaging unvisited North Village at (5, 1) (TILE_COMMAND_20) triggers ruins MapChange (id 0). */
    ClearFlag(EVFLAG_TMP(20));
    StartAvailableTileEvent(5, 1);
    EXPECT(sCallEventCount == 2);
    EXPECT(sTileChangeCount == 3);
    EXPECT(sLastTileChangeId == 0);

    /* 7. Visiting House (8, 5) runs script with givenMoney == 0 and does NOT trigger CallTileChangeEvent. */
    StartAvailableTileEvent(8, 5);
    EXPECT(sCallEventCount == 3);
    EXPECT(sLastEventPtr == 0x08001003u);
    EXPECT(CheckFlag(EVFLAG_TMP(22)));
    EXPECT(sTileChangeCount == 3);

    printf("OK: EvCheck06_VILL + SearchAvailableEvent + StartAvailableTileEvent village closure verified\n");
    return 0;
}
