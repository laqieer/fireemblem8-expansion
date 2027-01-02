#include "global.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "agb_sram.h"
#include "bm.h"
#include "bmarch.h"
#include "bmbattle.h"
#include "bmcontainer.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmind.h"
#include "bmsave.h"
#include "bmtrap.h"
#include "bmtrick.h"
#include "chap_title.h"
#include "debugtools_internal.h"
#include "eventscript.h"
#include "expansion_config.h"
#include "fontgrp.h"
#include "hardware.h"
#include "uichapterstatus.h"
#include "worldmap.h"
#include "uimenu.h"
#include "bmmenu.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "EAstdlib.h"
#include "event.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/terrains.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"
#include "grado_tc3_terrains.h"

/* gPlaySt and gBmSt come from real linked src/bm.c. */
struct Unit gUnitArrayBlue[62];
struct Unit gUnitArrayRed[50];
struct Unit gUnitArrayGreen[20];
struct Unit gUnitArrayPurple[5];
struct Unit * gActiveUnit = NULL;
u32 gEventSlots[EVENT_SLOT_COUNT];
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];
struct ActionData gActionData;
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
CONST_DATA struct Unit * gUnitLookup[0x100] = { 0 };
CONST_DATA struct CharacterData gCharacterData[0x100] = { { 0 } };
CONST_DATA struct ClassData gClassData[0x100] = { { 0 } };
struct LCDControlBuffer gLCDControlBuffer;
u8 gGenericBuffer[0x2000];
struct GMapData gGMData;
struct Struct030017A0 gDungeonState;
struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };
struct Font * gActiveFont = NULL;
struct Font gDefaultFont;
ChapTitle chap_title_data[0x50];

static struct CharacterData sTestCharData[0x100];
static struct ClassData sTestClassData[0x100];
static u8 sTestBmMapUnitRows[32][32];
static u8 * sTestBmMapUnitPtrs[32];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
static u16 sTestBmMapBaseTileRows[32][32];
static int sTestTc3TerrainActive = 0;
struct Vec2 gBmMapSize = { 26, 20 };
static u8 sTestSram[CART_SRAM_SIZE];
static int sTestGameClock = 4321;
static u32 sTestEventSlotCounter = 0u;
static const u16 * sLastCalledEvent = NULL;
static int sCallEventCount = 0;
static const u16 * sLastBattleEvent = NULL;
static u16 sLastBattleQuoteMsg = 0;
static int sTileChangeCallCount = 0;
static int sLastTileChangeId = -1;
static char sLastTitleStr[64];
static int sBonusLevelCalls = 0;
static int sBlendClearCount = 0;
static int sLastNextChapter = -1;
static u32 sExecEvBits = 0;
static int sExecFaduCount = 0;
static int sExecFaduAtFirstMenu = -1;
static int sExecEvBitModCount = 0;
static u16 sExecEvBitModSeq[16];
static int sExecGiveItemCount = 0;

enum TestMenuActionKind
{
    TEST_MENU_SELECT_ITEM = 1,
    TEST_MENU_PRESS_B = 2,
};

struct TestMenuAction
{
    enum TestMenuActionKind kind;
    int itemIdx;
    u16 expectFirstMsg;
    int expectBBlocked;
};

static struct TestMenuAction sMenuQueue[16];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;
static int sMenuCallCount = 0;

static void ResetMenuQueue(void)
{
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;
    sMenuCallCount = 0;
}

static void PushMenuSelect(u16 expectFirstMsg, int itemIdx)
{
    sMenuQueue[sMenuQueueLen].kind = TEST_MENU_SELECT_ITEM;
    sMenuQueue[sMenuQueueLen].itemIdx = itemIdx;
    sMenuQueue[sMenuQueueLen].expectFirstMsg = expectFirstMsg;
    sMenuQueue[sMenuQueueLen].expectBBlocked = 0;
    sMenuQueueLen++;
}

static void PushMenuBBlockedThenSelect(u16 expectFirstMsg, int itemIdx)
{
    sMenuQueue[sMenuQueueLen].kind = TEST_MENU_PRESS_B;
    sMenuQueue[sMenuQueueLen].itemIdx = itemIdx;
    sMenuQueue[sMenuQueueLen].expectFirstMsg = expectFirstMsg;
    sMenuQueue[sMenuQueueLen].expectBBlocked = 1;
    sMenuQueueLen++;
}

static void PushMenuBCancel(u16 expectFirstMsg)
{
    sMenuQueue[sMenuQueueLen].kind = TEST_MENU_PRESS_B;
    sMenuQueue[sMenuQueueLen].itemIdx = -1;
    sMenuQueue[sMenuQueueLen].expectFirstMsg = expectFirstMsg;
    sMenuQueue[sMenuQueueLen].expectBBlocked = 0;
    sMenuQueueLen++;
}

static void FailTest(const char * msg, int line)
{
    fprintf(stderr, "FAIL (line %d): %s\n", line, msg);
    exit(1);
}

#define EXPECT(cond) \
    do { \
        if (!(cond)) \
            FailTest(#cond, __LINE__); \
    } while (0)

extern int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId);
extern bool8 GradoNative_HasConvoyAccess(void);
extern int GradoHost_DebugToolsSelector_IsChapterAvailable(int chapterId);
extern int CallBeginningEvents(void);
extern void CallEndEvent(void);
extern s8 CheckBattleDefeatTalk(u8 pid);
extern void DisplayDefeatTalkForPid(u8 pid);
extern void StartAvailableTileEvent(s8 x, s8 y);
extern void StartAvailableChestTileEvent(s8 x, s8 y);
extern s8 TryCallSelectEvents(void);
extern s8 StartDestSelectedEvent(void);
extern s8 StartAfterUnitMovedEvent(void);
extern u8 SupplyUsability(const struct MenuItemDef * def, int number);

static void ActivateStoryNodeForChapter(u8 chapterIndex)
{
    int i;

    for (i = 0; i < NODE_MAX; i++)
    {
        if (gWMNodeData[i].chapteridx_eirika == chapterIndex)
        {
            gGMData.nodes[i].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
            gGMData.units[0].location = (u8)i;
            break;
        }
    }
}

static void ResetTestWorldRaw(u8 chapterIndex, u8 chapterStateBits, u8 controller)
{
    int i, y;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
    gActiveUnit = NULL;
    sLastCalledEvent = NULL;
    sCallEventCount = 0;
    sLastBattleEvent = NULL;
    sLastBattleQuoteMsg = 0;
    sTileChangeCallCount = 0;
    sLastTileChangeId = -1;
    sBonusLevelCalls = 0;
    sBlendClearCount = 0;
    sLastNextChapter = -1;
    sExecEvBits = 0;
    sExecFaduCount = 0;
    sExecFaduAtFirstMenu = -1;
    sExecEvBitModCount = 0;
    sExecGiveItemCount = 0;
    ResetMenuQueue();

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], 1, sizeof(sTestBmMapTerrainRows[y]));
        memset(sTestBmMapBaseTileRows[y], 0, sizeof(sTestBmMapBaseTileRows[y]));
    }
    for (i = 0; i < 0x100; i++)
    {
        sTestCharData[i].number = (u8)i;
        sTestCharData[i].attributes = 0;
        sTestClassData[i].number = (u8)i;
        sTestClassData[i].attributes = 0;
    }
    sTestCharData[GRADO_CHAR_AMELIA].attributes = CA_FEMALE | CA_LORD;
    sTestCharData[GRADO_CHAR_NPC_CH07_ORAN].attributes = CA_BOSS;
    sTestCharData[GRADO_CHAR_BALDRIC].attributes = CA_BOSS;
    sTestCharData[GRADO_CHAR_BOSS_CH07_DELVIN].attributes = CA_BOSS;
    sTestClassData[CLASS_ARCHER].attributes = CA_BALLISTAE;
    InitUnits();
    ClearTraps();

    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
    gPlaySt.config.controller = controller;
    gPlaySt.partyGoldAmount = 1000;
    sTestTc3TerrainActive = 0;
    ResetPermanentFlags();
}

static void LoadRealTc3MarIntoTestWorld(const char * marPath, int expectW, int expectH)
{
    FILE * fp = fopen(marPath, "rb");
    u8 raw[32 * 32 * 2];
    size_t wantBytes = (size_t)(expectW * expectH * 2);
    size_t got;
    int x, y;

    EXPECT(fp != NULL);
    EXPECT(expectW > 0 && expectW <= 32 && expectH > 0 && expectH <= 32);
    got = fread(raw, 1, sizeof(raw), fp);
    fclose(fp);
    EXPECT(got == wantBytes);
    gBmMapSize.x = (s16)expectW;
    gBmMapSize.y = (s16)expectH;
    sTestTc3TerrainActive = 1;
    for (y = 0; y < expectH; y++)
    {
        for (x = 0; x < expectW; x++)
        {
            size_t off = (size_t)((y * expectW + x) * 2);
            u16 word = (u16)raw[off] | ((u16)raw[off + 1] << 8);
            u16 baseTile = (u16)(word >> 3);
            u16 metatile = (u16)((baseTile >> 2) & 0x3FFu);
            sTestBmMapBaseTileRows[y][x] = baseTile;
            sTestBmMapTerrainRows[y][x] = sGradoTc3TerrainLookup[metatile];
        }
    }
}

static void ResetTestWorld(u8 chapterIndex, u8 chapterStateBits, u8 controller)
{
    ResetTestWorldRaw(chapterIndex, chapterStateBits, controller);
    ActivateStoryNodeForChapter(chapterIndex);
}

/* Advances to the MNC2 destination chapter WITHOUT modifying gGMData so real
 * GetBattleMapKind() / CallBeginningEvents() / CallEndEvent() observe the exact
 * world-map state produced by the previous chapter's clear hook. */
static void TransitionChapterPreservingWorldMap(u8 nextChapter)
{
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    gActiveUnit = NULL;
    sLastCalledEvent = NULL;
    sCallEventCount = 0;
    sLastNextChapter = -1;
    sExecEvBits = 0;
    sExecFaduCount = 0;
    sExecEvBitModCount = 0;
    ResetMenuQueue();
    gPlaySt.chapterIndex = nextChapter;
}

static void PrepareUnitsForHostSave(void)
{
    int i;
    for (i = 0; i < 62; i++)
    {
        gUnitArrayBlue[i].index = (u8)(FACTION_BLUE + i + 1);
        if (gUnitArrayBlue[i].pClassData == NULL)
            gUnitArrayBlue[i].pClassData = &sTestClassData[0];
    }
    for (i = 0; i < 50; i++)
    {
        gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1);
        if (gUnitArrayRed[i].pClassData == NULL)
            gUnitArrayRed[i].pClassData = &sTestClassData[0];
    }
    for (i = 0; i < 20; i++)
    {
        gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1);
        if (gUnitArrayGreen[i].pClassData == NULL)
            gUnitArrayGreen[i].pClassData = &sTestClassData[0];
    }
}

static int CountUnitItemId(const struct Unit * unit, int itemId)
{
    int i, count = 0;
    if (unit == NULL)
        return 0;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if ((unit->items[i] & 0xFF) == itemId)
            count++;
    return count;
}

static bool TestUnitHasItemId(const struct Unit * unit, int itemId)
{
    return CountUnitItemId(unit, itemId) > 0;
}

/* Decode real compiled EventListScr locationBasedEvents safely on 64-bit host so
 * native IsThereClosedChestAt / StartAvailableChestTileEvent execute faithfully. */
int GetAvailableTileEventCommand(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH)
        return TILE_COMMAND_NONE;
    if (grp == NULL || grp->locationBasedEvents == NULL)
        return TILE_COMMAND_NONE;

    scr = grp->locationBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_SHOP)
        {
            s8 ex = (s8)(scr[2] & 0xFFu);
            s8 ey = (s8)((scr[2] >> 8) & 0xFFu);
            u8 tcmd = (u8)((scr[2] >> 16) & 0xFFu);
            if (ex == x && ey == y && (flag == 0 || !CheckFlag(flag)))
                return tcmd;
        }
        scr += 3;
    }
    return TILE_COMMAND_NONE;
}

struct Unit * GetUnit(int id)
{
    if (id <= 0 || id >= 0x100) return NULL;
    if (id < FACTION_GREEN) { int idx = id - 1; return (idx >= 0 && idx < 62) ? &gUnitArrayBlue[idx] : NULL; }
    if (id < FACTION_RED) { int idx = id - FACTION_GREEN - 1; return (idx >= 0 && idx < 20) ? &gUnitArrayGreen[idx] : NULL; }
    if (id < FACTION_PURPLE) { int idx = id - FACTION_RED - 1; return (idx >= 0 && idx < 50) ? &gUnitArrayRed[idx] : NULL; }
    return NULL;
}

struct Unit * GetUnitFromCharId(int charId)
{
    int i;
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && u->pCharacterData->number == charId)
            return u;
    }
    return NULL;
}

static struct Unit * AllocUnitForFaction(int faction)
{
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData == NULL)
        {
            memset(u, 0, sizeof(*u));
            u->index = (u8)i;
            u->pClassData = &sTestClassData[0];
            return u;
        }
    }
    return NULL;
}

void ClearUnit(struct Unit * unit)
{
    if (unit != NULL)
    {
        u8 idx = unit->index;
        memset(unit, 0, sizeof(*unit));
        unit->index = idx;
    }
}

void UnitChangeFaction(struct Unit * unit, int faction)
{
    struct Unit copy;
    struct Unit * dst;
    if (unit == NULL || unit->pCharacterData == NULL || UNIT_FACTION(unit) == faction) return;
    copy = *unit;
    ClearUnit(unit);
    dst = AllocUnitForFaction(faction);
    EXPECT(dst != NULL);
    copy.index = dst->index;
    *dst = copy;
}

struct Unit * LoadUnit(const struct UnitDefinition * d)
{
    int faction, k;
    struct Unit * u;
    if (d == NULL || d->charIndex == 0)
        return NULL;
    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
    u = (faction == FACTION_BLUE) ? GetUnitFromCharId(d->charIndex) : NULL;
    if (u == NULL)
        u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);
    u->pCharacterData = &sTestCharData[d->charIndex];
    u->pClassData = &sTestClassData[d->classIndex];
    u->level = d->level;
    u->maxHP = 28;
    u->curHP = 28;
    u->pow = 10;
    u->xPos = d->xPosition;
    u->yPos = d->yPosition;
    u->ai1 = d->ai[0];
    u->ai2 = d->ai[1];
    for (k = 0; k < 4; k++)
        u->items[k] = d->items[k];
    u->items[4] = 0;
    u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
    return u;
}

int LoadUnits(const struct UnitDefinition * defs)
{
    int idx = 0;
    if (defs == NULL) return 0;
    while (defs[idx].charIndex != 0)
    {
        LoadUnit(&defs[idx]);
        idx++;
    }
    return idx;
}

void UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit != NULL && levelCount != 0)
    {
        sBonusLevelCalls++;
        unit->pow = (s8)(unit->pow + levelCount);
    }
}

bool UnitAddItem(struct Unit * unit, int item)
{
    int i;
    if (unit == NULL) return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if (unit->items[i] == 0) { unit->items[i] = (u16)item; return TRUE; }
    return FALSE;
}

int MakeNewItem(int item)
{
    int id = item & 0xFF;
    int uses = (id == ITEM_BALLISTA_REGULAR) ? 5 : 10;
    return id | (uses << 8);
}

int GetItemUses(int item) { return (item >> 8) & 0xFF; }

static struct SMSHandle sTestSmsHandles[100];

void RefreshEntityBmMaps(void)
{
    int y, i;
    int maxX = (gBmMapSize.x > 0 && gBmMapSize.x <= 32) ? gBmMapSize.x : 32;
    int maxY = (gBmMapSize.y > 0 && gBmMapSize.y <= 32) ? gBmMapSize.y : 32;

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
    }
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL
            && (u->state & (US_DEAD | US_HIDDEN)) == 0
            && u->xPos >= 0 && u->xPos < maxX && u->yPos >= 0 && u->yPos < maxY)
        {
            sTestBmMapUnitRows[u->yPos][u->xPos] = u->index;
        }
    }
}

void RefreshUnitSprites(void)
{
    int i;
    int slot = 1;

    memset(sTestSmsHandles, 0, sizeof(sTestSmsHandles));
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL)
            continue;
        u->pMapSpriteHandle = NULL;
        if ((u->state & (US_HIDDEN | US_BIT9)) != 0)
            continue;
        if (u->xPos < 0 || u->yPos < 0 || u->xPos >= 20 || u->yPos >= 20)
            continue;
        if (gBmMapUnit == NULL || gBmMapUnit[u->yPos] == NULL || gBmMapUnit[u->yPos][u->xPos] == 0)
            continue;
        if (slot < 100)
        {
            struct SMSHandle * h = &sTestSmsHandles[slot++];
            h->xDisplay = (s16)(u->xPos * 16);
            h->yDisplay = (s16)(u->yPos * 16);
            h->config = 0;
            u->pMapSpriteHandle = h;
        }
    }
}

static int CountFaction(int faction)
{
    int s = faction + 1;
    int e = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, c = 0;
    for (i = s; i < e; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && !(u->state & US_DEAD)) c++;
    }
    return c;
}

/* World-map link buffer and opaque sprite symbols referenced by real src/worldmap_path.c. */
struct GMapNodeLink gUnk_10[NODE_MAX];
u8 gWorldmapSprite_2[1], gWorldmapSprite_3[1], gWorldmapSprite_4[1], gWorldmapSprite_5[1],
   gWorldmapSprite_6[1], gWorldmapSprite_7[1], gWorldmapSprite_8[1], gWorldmapSprite_9[1],
   gWorldmapSprite_10[1], gWorldmapSprite_11[1], gWorldmapSprite_12[1], gWorldmapSprite_13[1],
   gWorldmapSprite_14[1], gWorldmapSprite_15[1], gWorldmapSprite_16[1], gWorldmapSprite_17[1],
   gWorldmapSprite_18[1], gWorldmapSprite_19[1], gWorldmapSprite_20[1], gWorldmapSprite_21[1],
   gWorldmapSprite_22[1], gWorldmapSprite_23[1], gWorldmapSprite_24[1], gWorldmapSprite_25[1],
   gWorldmapSprite_26[1], gWorldmapSprite_27[1], gWorldmapSprite_28[1], gWorldmapSprite_29[1],
   gWorldmapSprite_30[1], gWorldmapSprite_31[1], gWorldmapSprite_32[1], gWorldmapSprite_33[1];

/* GetNextUnclearedChapter() comes from real linked src/worldmap_path.c. */
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d; (void)n; return MENU_ENABLED; }

struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p)
{
    (void)p;
    EXPECT(d != NULL && d->menuItems != NULL);
    EXPECT((sExecEvBits & (1u << 2)) == 0);
    EXPECT((sExecEvBits & (1u << 8)) == 0);
    if (sExecFaduAtFirstMenu < 0)
        sExecFaduAtFirstMenu = sExecFaduCount;
    sMenuCallCount++;
    if (sMenuQueuePos < sMenuQueueLen)
    {
        const struct TestMenuAction * act = &sMenuQueue[sMenuQueuePos++];
        EXPECT(d->menuItems[0].nameMsgId == act->expectFirstMsg);
        if (act->kind == TEST_MENU_PRESS_B)
        {
            u8 bres;
            EXPECT(d->onBPress != NULL);
            bres = d->onBPress(NULL, NULL);
            if (act->expectBBlocked)
            {
                EXPECT((bres & MENU_ACT_END) == 0 && (bres & MENU_ACT_SND6B) != 0);
                EXPECT(act->itemIdx >= 0 && d->menuItems[act->itemIdx].onSelected != NULL);
                EXPECT((d->menuItems[act->itemIdx].onSelected(NULL, NULL) & MENU_ACT_END) != 0);
            }
            else
            {
                EXPECT((bres & MENU_ACT_END) != 0);
            }
        }
        else
        {
            EXPECT(act->itemIdx >= 0 && d->menuItems[act->itemIdx].onSelected != NULL);
            EXPECT((d->menuItems[act->itemIdx].onSelected(NULL, NULL) & MENU_ACT_END) != 0);
        }
    }
    return NULL;
}

void StartArmoryScreen(struct Unit * u, const u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void CallEvent(const u16 * ev, u8 t) { (void)t; sCallEventCount++; sLastCalledEvent = ev; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { (void)m; }
void CallBattleQuoteEventInBattle(u16 m) { sLastBattleQuoteMsg = m; }
void EventEngine_CreateBattle(const u16 * ev) { sLastBattleEvent = ev; }
/* GetBattleMapKind() and SetCursorMapPosition() come from real linked src/worldmap_path.c and src/bm.c. */
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y)
{
    if (e == 0 && a == 0 && b == 0 && y == 0)
        sBlendClearCount++;
}
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
int GetUnitItemSlot(struct Unit * u, int i) { (void)u; (void)i; return -1; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
void CpuSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void CpuFastSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void Decompress(void const * s, void * d) { (void)s; (void)d; }
char * GetStringFromIndex(int idx) { snprintf(sLastTitleStr, sizeof(sLastTitleStr), "M%04X", idx & 0xFFFF); return sLastTitleStr; }
void InitText(struct Text * th, int w) { memset(th, 0, sizeof(*th)); th->tile_width = (u8)w; }
int GetStringTextCenteredPos(int x, const char * s) { (void)x; (void)s; return 8; }
void Text_InsertDrawString(struct Text * th, int x, int c, const char * s) { (void)th; (void)x; (void)c; (void)s; }
void InitTextFont(struct Font * f, void * d, int c, int t) { memset(f, 0, sizeof(*f)); f->vramDest = d; f->chr_counter = (u16)c; f->tileref = (u16)t; }
void SetTextFont(struct Font * f) { gActiveFont = f; }
u16 gPaletteBuffer[0x200];
s8 sModifiedPalette;
int BattleEventEngineExists(void) { return 0; }
void CopyToPaletteBuffer(const void * s, int b, int sz) { (void)s; (void)b; (void)sz; }
struct ActiveEventRegistry gActiveEventRegistry;
void RefreshAllies(void) {}
int GetItemIndex(int item) { return item & 0xFF; }

/* GetMapChangeIdAt() comes from real linked src/bmtrick.c. */
void CallTileChangeEvent(u16 id)
{
    const struct MapChange * mc = (const struct MapChange *)GetChapterMapChangesPointer(gPlaySt.chapterIndex);

    sTileChangeCallCount++;
    sLastTileChangeId = (int)id;
    if (mc == NULL)
        return;
    while (mc->id >= 0)
    {
        if (mc->id == (s8)id && mc->data != NULL)
        {
            const u16 * tileIt = (const u16 *)mc->data;
            int iy, ix;
            for (iy = 0; iy < mc->ySize; iy++)
            {
                for (ix = 0; ix < mc->xSize; ix++)
                {
                    u16 tile = *tileIt++;
                    if (tile != 0)
                    {
                        int tx = mc->xOrigin + ix;
                        int ty = mc->yOrigin + iy;
                        EXPECT(tx >= 0 && tx < gBmMapSize.x && ty >= 0 && ty < gBmMapSize.y);
                        sTestBmMapBaseTileRows[ty][tx] = tile;
                        if (sTestTc3TerrainActive)
                            sTestBmMapTerrainRows[ty][tx] = sGradoTc3TerrainLookup[(tile >> 2) & 0x3FFu];
                        else if ((tile >> 2) == 1u)
                            sTestBmMapTerrainRows[ty][tx] = TERRAIN_CHEST_EMPTY;
                        else if ((tile >> 2) == 33u)
                            sTestBmMapTerrainRows[ty][tx] = TERRAIN_CHEST_FULL;
                    }
                }
            }
            break;
        }
        ++mc;
    }
}
static int sTestNextRn100 = 50;
static int sTestUnitLuckBonus = 0;
int NextRN_100(void) { return sTestNextRn100; }
int GetUnitLuck(struct Unit * unit) { return unit != NULL ? (int)unit->lck + sTestUnitLuckBonus : 0; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void StartArmoryScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartSecretShopScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
CONST_DATA EventScr EventScr_GameOver[] = { 0 };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };
CONST_DATA EventListScr EventScr_SkirmishCommonBeginning[] = { 0 };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { 0 };

const struct CharacterData * GetCharacterData(int id) { return (id > 0 && id < 0x100) ? &sTestCharData[id] : NULL; }
const struct ClassData * GetClassData(int id) { return (id > 0 && id < 0x100) ? &sTestClassData[id] : NULL; }
void InitUnits(void)
{
    int i;
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    for (i = 0; i < 62; i++) { gUnitArrayBlue[i].index = (u8)(i + 1); gUnitArrayBlue[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 50; i++) { gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1); gUnitArrayRed[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 20; i++) { gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1); gUnitArrayGreen[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 5; i++) { gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1); gUnitArrayPurple[i].pClassData = &sTestClassData[0]; }
}
int GetUnitMaxHp(struct Unit * u) { return (u != NULL && u->maxHP > 0) ? u->maxHP : 20; }
void SetUnitHp(struct Unit * u, int v) { if (u != NULL) u->curHP = (s8)v; }
int StringCompare(const char * a, const char * b) { return strcmp(a, b) == 0; }
u32 GetGameClock(void) { return (u32)sTestGameClock; }
void SetGameTime(int v) { sTestGameClock = v; }
void WritePidStats(void * d) { (void)d; }
void ReadPidStats(void * s) { (void)s; }
void WriteChapterStats(void * d) { (void)d; }
void ReadChapterStats(const void * s) { (void)s; }
/* WriteWorldMapStuff(), ReadWorldMapStuff(), StoreGMMonsterRnState(), LoadGMMonsterRnState()
 * come from real linked src/bmsave-gmap.c. */
void StoreRNStateToActionStruct(void) {}
void LoadRNStateFromActionStruct(void) {}
void GetForceDisabledMenuItems(u8 l[MENU_OVERRIDE_MAX]) { memset(l, 0, MENU_OVERRIDE_MAX); }
void SetForceDisabledMenuItems(u8 l[MENU_OVERRIDE_MAX]) { (void)l; }
u32 GetEventSlotCounter(void) { return sTestEventSlotCounter; }
void SetEventSlotCounter(u32 v) { sTestEventSlotCounter = v; }
void ExpansionUiPrefs_ApplySaved(void) {}
static void Host_ReadSramFast(void const * s, void * d, u32 sz) { memcpy(d, s, sz); }
static u32 Host_VerifySramFast(void const * s, void * d, u32 sz) { return memcmp(s, d, sz) == 0 ? 0u : 1u; }
static u32 Host_VerifySramValueFast(void const * s, u8 v, u32 sz) { const u8 * p = (const u8 *)s; u32 i; for (i = 0; i < sz; i++) if (p[i] != v) return 1u; return 0u; }
void (*ReadSramFast)(void const *, void *, u32) = Host_ReadSramFast;
u32 (*VerifySramFast)(void const *, void *, u32) = Host_VerifySramFast;
u32 (*VerifySramValueFast)(void const *, u8, u32) = Host_VerifySramValueFast;
void SetSramFastFunc(void) { ReadSramFast = Host_ReadSramFast; VerifySramFast = Host_VerifySramFast; VerifySramValueFast = Host_VerifySramValueFast; }
void WriteSramFast(const u8 * s, u8 * d, u32 sz) { memcpy(d, s, sz); }
u32 WriteAndVerifySramFast(void const * s, void * d, u32 sz) { memcpy(d, s, sz); return 0u; }
u32 ComputeChecksum32(const u32 * b, int sz)
{
    const u16 * p = (const u16 *)b; u16 a = 0, x = 0; int i;
    for (i = 0; i + 1 < sz; i += 2) { a = (u16)(a + p[i / 2]); x = (u16)(x ^ p[i / 2]); }
    return (u32)a | ((u32)x << 16);
}
void * __wrap_SramOffsetToAddr(u16 o) { return (void *)(sTestSram + o); }
u16 __wrap_SramAddrToOffset(void * a) { return (u16)((u8 *)a - sTestSram); }

static void ResetTestSram(void)
{
    struct GlobalSaveInfo info;
    struct ExpansionSaveMeta meta;
    gSram = (struct SaveBlocks *)sTestSram;
    SetSramFastFunc();
    memset(sTestSram, 0, sizeof(sTestSram));
    gBoolSramWorking = true;
    memset(&info, 0, sizeof(info));
    memcpy(info.name, "AGB-FE9", 8);
    info.magic32 = SAVEMAGIC32;
    info.magic16 = SAVEMAGIC16;
    info.last_game_save_id = SAVE_ID_GAME0;
    WriteGlobalSaveInfo(&info);
    BuildCurrentExpansionSaveMeta(&meta);
    WriteAndVerifySramFast(&meta, &gSram->expansionSaveMeta, sizeof(meta));
}

static int FindEventLabel(const EventScr * scr, u16 labelId)
{
    int i;
    EventScr endWord = _EvtArg0(EV_CMD_END, 2, 0, 0);
    EventScr labelWord = _EvtArg0(EV_CMD_LABEL, 2, 0, labelId);

    for (i = 0; i < 1024; i++)
    {
        if (scr[i] == endWord)
            break;
        if (scr[i] == labelWord)
            return i;
    }
    return -1;
}

/* Deterministic bytecode interpreter executing real production EventScr arrays. */
static int ExecuteTestEventScript(const EventScr * scr, u16 * msgsOut, int maxMsgs)
{
    int pc = 0;
    int steps = 0;
    int msgCount = 0;

    EXPECT(scr != NULL);
    while (steps < 2048)
    {
        EventScr word = scr[pc];
        u8 cmd = (u8)((word >> 8) & 0xFFu);
        u8 lenHalf = (u8)((word >> 4) & 0xFu);
        u8 sub = (u8)(word & 0xFu);
        u16 arg0 = (u16)((word >> 16) & 0xFFFFu);
        int stride = (lenHalf >= 2) ? (lenHalf / 2) : 1;

        steps++;
        gEventSlots[0] = 0;

        if (cmd == EV_CMD_END)
            break;

        if (cmd == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (msgsOut != NULL)
            {
                EXPECT(msgCount < maxMsgs);
                msgsOut[msgCount] = arg0;
            }
            msgCount++;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_ASMC)
        {
            void (*fn)(void *) = (void (*)(void *))(uintptr_t)scr[pc + 1];
            EXPECT(fn != NULL);
            fn(NULL);
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_SVAL)
        {
            EXPECT(arg0 < EVENT_SLOT_COUNT);
            gEventSlots[arg0] = scr[pc + 1];
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_EVSET)
        {
            if (sub == EVSUBCMD_ENUT)
                SetFlag(arg0);
            else if (sub == EVSUBCMD_ENUF)
                ClearFlag(arg0);
            else if (sub == EVSUBCMD_EVBIT_T && arg0 < 32)
                sExecEvBits |= (1u << arg0);
            else if (sub == EVSUBCMD_EVBIT_F && arg0 < 32)
                sExecEvBits &= ~(1u << arg0);
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_EVCHECK)
        {
            if (sub == EVSUBCMD_CHECK_EVBIT)
                gEventSlots[EVT_SLOT_C] = (arg0 < 32 && (sExecEvBits & (1u << arg0)) != 0) ? 1u : 0u;
            else if (sub == EVSUBCMD_CHECK_EVENTID)
                gEventSlots[EVT_SLOT_C] = CheckFlag(arg0) ? 1u : 0u;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_EVBITMODIFY)
        {
            if (sExecEvBitModCount < 16)
                sExecEvBitModSeq[sExecEvBitModCount] = arg0;
            sExecEvBitModCount++;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_FADE)
        {
            if ((sExecEvBits & (1u << 2)) == 0)
            {
                if (sub == EVSUBCMD_FADU)
                {
                    sExecFaduCount++;
                    sExecEvBits &= ~(1u << 8);
                }
                else if (sub == EVSUBCMD_FADI)
                {
                    sExecEvBits |= (1u << 8);
                }
            }
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTO)
        {
            s16 pid = (s16)arg0;
            struct Unit * target = (pid == CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(pid);
            EXPECT(target != NULL);
            EXPECT(UnitAddItem(target, MakeNewItem((int)(gEventSlots[EVT_SLOT_3] & 0xFFFFu))));
            sExecGiveItemCount++;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTOMAIN)
        {
            s16 pid = (s16)arg0;
            struct Unit * target = (pid == CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(pid);
            EXPECT(target != NULL && UNIT_FACTION(target) == FACTION_BLUE);
            gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
        {
            sLastNextChapter = (int)arg0;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GOTO)
        {
            int target = FindEventLabel(scr, arg0);
            EXPECT(target >= 0);
            pc = target + 1;
            continue;
        }

        if (cmd == EV_CMD_BRANCH)
        {
            u16 s1 = (u16)(scr[pc + 1] & 0xFFFFu);
            u16 s2 = (u16)((scr[pc + 1] >> 16) & 0xFFFFu);
            int take = 0;
            EXPECT(s1 < EVENT_SLOT_COUNT && s2 < EVENT_SLOT_COUNT);
            if (sub == EVSUBCMD_BEQ)
                take = (gEventSlots[s1] == gEventSlots[s2]);
            else if (sub == EVSUBCMD_BNE)
                take = (gEventSlots[s1] != gEventSlots[s2]);
            if (take)
            {
                int target = FindEventLabel(scr, arg0);
                EXPECT(target >= 0);
                pc = target + 1;
            }
            else
            {
                pc += stride;
            }
            continue;
        }

        pc += stride;
    }

    EXPECT(steps < 2048);
    return msgCount;
}

static bool TestHasMsg(const u16 * msgs, int count, u16 target)
{
    int i;
    for (i = 0; i < count; i++)
        if (msgs[i] == target)
            return TRUE;
    return FALSE;
}

static int HasCharTalkEvent(u8 pidA, u8 pidB)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (grp == NULL || grp->characterBasedEvents == NULL)
        return 0;
    scr = grp->characterBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_CHAR)
        {
            u8 ePidA = (u8)(scr[2] & 0xFFu);
            u8 ePidB = (u8)((scr[2] >> 8) & 0xFFu);
            if ((flag == 0 || !CheckFlag(flag)) && (ePidA == 0 || ePidA == pidA) && ePidB == pidB)
                return 1;
            scr += 4;
        }
        else
        {
            scr += 3;
        }
    }
    return 0;
}

/* Mirrors FE8 StartCharacterEvent -> StartEventFromInfo (pre-sets flag BEFORE executing script!). */
static int RunCharTalkEvent(u8 pidA, u8 pidB, u16 * msgsOut, int maxMsgs)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (grp == NULL || grp->characterBasedEvents == NULL)
        return -1;
    scr = grp->characterBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_CHAR)
        {
            u8 ePidA = (u8)(scr[2] & 0xFFu);
            u8 ePidB = (u8)((scr[2] >> 8) & 0xFFu);
            if ((flag == 0 || !CheckFlag(flag)) && (ePidA == 0 || ePidA == pidA) && ePidB == pidB)
            {
                const EventScr * ev = (const EventScr *)(uintptr_t)scr[1];
                SetFlag(flag);
                return ExecuteTestEventScript(ev, msgsOut, maxMsgs);
            }
            scr += 4;
        }
        else
        {
            scr += 3;
        }
    }
    return -1;
}

static int RunLocationScriptAt(s8 x, s8 y, u16 * msgsOut, int maxMsgs)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (grp == NULL || grp->locationBasedEvents == NULL)
        return -1;
    scr = grp->locationBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL)
        {
            s8 ex = (s8)(scr[2] & 0xFFu);
            s8 ey = (s8)((scr[2] >> 8) & 0xFFu);
            if (ex == x && ey == y && (flag == 0 || !CheckFlag(flag)))
            {
                const EventScr * ev = (const EventScr *)(uintptr_t)scr[1];
                SetFlag(flag);
                return ExecuteTestEventScript(ev, msgsOut, maxMsgs);
            }
        }
        scr += 3;
    }
    return -1;
}

/* Executes matching AFEV and AREA entries in real miscBasedEvents (mirroring RunWaitEvents). */
static int RunMiscWaitEvents(u16 * msgsOut, int maxMsgs)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;
    int totalMsgs = 0;

    if (grp == NULL || grp->miscBasedEvents == NULL)
        return 0;
    scr = grp->miscBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_FLAG)
        {
            u32 reqFlag = (u32)scr[2];
            int condMet;
            if (reqFlag == EVFLAG_DEFEAT_ALL)
                condMet = (CountFaction(FACTION_RED) == 0);
            else
                condMet = (reqFlag == 0 || reqFlag == 100 || CheckFlag((int)reqFlag));
            if ((flag == 0 || !CheckFlag(flag)) && condMet)
            {
                const EventScr * ev = (const EventScr *)(uintptr_t)scr[1];
                SetFlag(flag);
                if (ev != NULL && (uintptr_t)ev != (uintptr_t)EVENT_NOSCRIPT)
                    totalMsgs += ExecuteTestEventScript(ev,
                        msgsOut ? msgsOut + totalMsgs : NULL,
                        msgsOut ? (maxMsgs - totalMsgs) : 0);
            }
        }
        else if (cmd == EVT_LIST_CMD_AREA)
        {
            if (gActiveUnit != NULL && (flag == 0 || !CheckFlag(flag)))
            {
                s8 x1 = (s8)(scr[2] & 0xFFu);
                s8 y1 = (s8)((scr[2] >> 8) & 0xFFu);
                s8 x2 = (s8)((scr[2] >> 16) & 0xFFu);
                s8 y2 = (s8)((scr[2] >> 24) & 0xFFu);
                if (gActiveUnit->xPos >= x1 && gActiveUnit->xPos <= x2
                    && gActiveUnit->yPos >= y1 && gActiveUnit->yPos <= y2)
                {
                    const EventScr * ev = (const EventScr *)(uintptr_t)scr[1];
                    SetFlag(flag);
                    totalMsgs += ExecuteTestEventScript(ev,
                        msgsOut ? msgsOut + totalMsgs : NULL,
                        msgsOut ? (maxMsgs - totalMsgs) : 0);
                }
            }
        }
        scr += 3;
    }
    return totalMsgs;
}

static void VerifyFullDeploymentTable(const struct ChapterEventGroup * grp, int minSlots)
{
    const struct UnitDefinition * normal = grp->playerUnitsInNormal;
    const struct UnitDefinition * hard = grp->playerUnitsInHard;
    int count = 0;
    int i, j;

    EXPECT(normal != NULL && hard != NULL);
    while (normal[count].charIndex != 0)
        count++;
    EXPECT(count >= minSlots);
    for (i = 0; i < count; i++)
    {
        EXPECT(hard[i].charIndex != 0);
        for (j = i + 1; j < count; j++)
            EXPECT(!(normal[i].xPosition == normal[j].xPosition && normal[i].yPosition == normal[j].yPosition));
    }
}

/* TEST-CH05-MAIN + TEST-CH05X-LOCKED/UNLOCKED */
static void RunTestCh05AndGaidenGate(void)
{
    u16 val = 0;
    u16 msgs[16];
    int n;
    u32 goldBefore;
    struct Unit * amelia;
    struct Unit * enemy;

    /* 0. Finding 1: Full CH-05 deployment table (>= 9 unique walkable slots, separate from 2-unit fallback). */
    VerifyFullDeploymentTable(&gGradoCh05Events, 9);

    /* 1. Locked path via REAL EventScr_GradoCh05_Ending bytecode:
     *    without salvaging Lyon's lockbox -> MNC2(GRADO_CHAPTER_CH06) & Vera auto-joins! */
    ResetTestWorld(GRADO_CHAPTER_CH05, 0, 1);
    EXPECT(GetROMChapterStruct(GRADO_CHAPTER_CH05)->goalWindowDataType == GOAL_TYPE_SEIZE);
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH05) == &gGradoCh05Events);
    GradoCh05_InitOpeningState();
    EXPECT(CountFaction(FACTION_BLUE) == 2); /* Fallback loads only 2 units, NOT full deploy table */
    EXPECT(GetUnitFromCharId(GRADO_CHAR_VERA) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_VERA)) == FACTION_GREEN);
    EXPECT(GradoCh05_IsCh05xUnlocked() == 0);

    /* Finding 7 regression: PostAction omen check MUST reset stale gEventSlots[EVT_SLOT_C]=99
     * on early-return paths (NULL active unit, red active unit, and repeat after EVFLAG_TMP(16))! */
    gEventSlots[EVT_SLOT_C] = 99;
    gActiveUnit = NULL;
    n = RunMiscWaitEvents(msgs, 16);
    EXPECT(gEventSlots[EVT_SLOT_C] == 0 && n == 0);

    enemy = GetUnitFromCharId(GRADO_CHAR_BOSS_CH05_CORBIN);
    EXPECT(enemy != NULL);
    enemy->xPos = 13;
    enemy->yPos = 9;
    gActiveUnit = enemy;
    gEventSlots[EVT_SLOT_C] = 99;
    n = RunMiscWaitEvents(msgs, 16);
    EXPECT(gEventSlots[EVT_SLOT_C] == 0 && n == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05_OMEN, GRADO_CHAPTER_CH05, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    amelia->xPos = 13;
    amelia->yPos = 9;
    gActiveUnit = amelia;
    n = RunMiscWaitEvents(msgs, 16);
    EXPECT(n == 1 && msgs[0] == GRADO_MSG_SCN_CH05_OMEN_RECORD);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05_OMEN, GRADO_CHAPTER_CH05, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Repeat after EVFLAG_TMP(16) set with stale EVT_SLOT_C = 99 -> resets to 0, zero replay! */
    gEventSlots[EVT_SLOT_C] = 99;
    n = RunMiscWaitEvents(msgs, 16);
    EXPECT(gEventSlots[EVT_SLOT_C] == 0 && n == 0);

    sLastNextChapter = -1;
    n = ExecuteTestEventScript(gGradoCh05Events.endingSceneEvents, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH05_END_01_LOCKED));
    EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH05_END_01_UNLOCKED));
    EXPECT(sLastNextChapter == GRADO_CHAPTER_CH06);
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_VERA)) == FACTION_BLUE);

    /* 2. Unlocked path: BOTH StartAvailableChestTileEvent (ExecKeyItem/ActionPick path!) AND
     *    StartAvailableTileEvent + GIVEITEMTO(ITEM_ANIMA_ELFIRE) + MNC2(CH05X) + Suspend & Normal SRAM! */
    ResetTestWorld(GRADO_CHAPTER_CH05, PLAY_FLAG_HARD, 1);
    ResetTestSram();
    GradoCh05_InitOpeningState();
    EXPECT(sBonusLevelCalls > 0);
    /* Write chapter-entry backing normal save (exact FE8 lifecycle before mid-chapter Suspend). */
    PrepareUnitsForHostSave();
    WriteGameSave(SAVE_ID_GAME0);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    gActiveUnit = amelia;

    /* Negative control: StartAvailableChestTileEvent on Village (3,2) must NOT dispatch! */
    StartAvailableChestTileEvent(3, 2);
    EXPECT(sCallEventCount == 0);

    /* Real StartAvailableChestTileEvent on (8,2) dispatches EventScr_GradoCh05_OpenLyonBox! */
    StartAvailableChestTileEvent(8, 2);
    EXPECT(sCallEventCount == 1 && sLastCalledEvent == (const u16 *)EventScr_GradoCh05_OpenLyonBox);
    StartAvailableChestTileEvent(8, 2); /* one-shot: EVFLAG_TMP(24) set -> IsThereClosedChestAt == FALSE! */
    EXPECT(sCallEventCount == 1);
    n = ExecuteTestEventScript((const EventScr *)sLastCalledEvent, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH05_LYONBOX_OPEN));
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_UI_NOTICE_CH05X_UNLOCKED));
    EXPECT(GradoCh05_IsCh05xUnlocked() == 1);

    /* Real StartAvailableChestTileEvent on (13,1) -> bytecode GIVEITEMTO gives Amelia ITEM_ANIMA_ELFIRE! */
    StartAvailableChestTileEvent(13, 1);
    EXPECT(sCallEventCount == 2 && sLastCalledEvent == (const u16 *)EventScr_GradoCh05_OpenChestElfire);
    EXPECT(!TestUnitHasItemId(amelia, ITEM_ANIMA_ELFIRE));
    ExecuteTestEventScript((const EventScr *)sLastCalledEvent, msgs, 16);
    EXPECT(TestUnitHasItemId(amelia, ITEM_ANIMA_ELFIRE));

    /* Mid-chapter Suspend save -> wipe ALL live RAM -> GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND)! */
    PrepareUnitsForHostSave();
    WriteSuspendSave(SAVE_ID_SUSPEND);
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(gPlaySt.chapterIndex == GRADO_CHAPTER_CH05);
        EXPECT(CheckFlag(EVFLAG_TMP(24)) && CheckFlag(EVFLAG_TMP(25)));
        EXPECT(GradoCh05_IsCh05xUnlocked() == 1);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL && TestUnitHasItemId(amelia, ITEM_ANIMA_ELFIRE));
        gActiveUnit = amelia;
    }

    /* Real StartAvailableTileEvent on (13,10) + Steward Village (3,2) bytecode! */
    goldBefore = gPlaySt.partyGoldAmount;
    StartAvailableTileEvent(13, 10);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh05_OpenChestGold);
    ExecuteTestEventScript((const EventScr *)sLastCalledEvent, msgs, 16);
    n = RunLocationScriptAt(3, 2, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH05_VISIT_STEWARD));
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 2500);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05_ARCHIVE_COUNT, GRADO_CHAPTER_CH05, &val) == GRADO_STATE_VALUE_VALID && val == 4);

    /* Ending bytecode branches to MNC2(GRADO_CHAPTER_CH05X)! */
    sLastNextChapter = -1;
    n = ExecuteTestEventScript(gGradoCh05Events.endingSceneEvents, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH05_END_01_UNLOCKED));
    EXPECT(sLastNextChapter == GRADO_CHAPTER_CH05X);

    /* Persist GRADO_FLAG_CH05X_OPEN + ARCHIVE_COUNT == 4 across real Normal SRAM save/reload! */
    PrepareUnitsForHostSave();
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_OPEN, GRADO_CHAPTER_CH05, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05_ARCHIVE_COUNT, GRADO_CHAPTER_CH05, &val) == GRADO_STATE_VALUE_VALID && val == 4);
    }
}

/* TEST-CH05X-MAIN */
static void RunTestCh05xMain(void)
{
    u16 val = 0;
    u16 msgs[16];
    int n;
    u32 goldBefore;
    struct Unit * amelia;
    struct Unit * enemy;

    /* Finding 1: Full CH-05X deployment table (>= 9 unique walkable slots). */
    VerifyFullDeploymentTable(&gGradoCh05xEvents, 9);

    /* Finding 8: Reverse order Final -> Suspend/Reload -> A -> B!
     * Reading final desk alone must NOT set GRADO_FLAG_CH05X_LETTERS_ALL; reading all 3 in any order DOES! */
    ResetTestWorld(GRADO_CHAPTER_CH05X, 0, 1);
    ResetTestSram();
    EXPECT(GetROMChapterStruct(GRADO_CHAPTER_CH05X)->goalWindowDataType == GOAL_TYPE_DEFEAT_ALL);
    GradoCh05x_InitOpeningState();
    PrepareUnitsForHostSave();
    WriteGameSave(SAVE_ID_GAME0);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    enemy = GetUnitFromCharId(GRADO_CHAR_BOSS_CH05X_ECHO);
    EXPECT(amelia != NULL && enemy != NULL);

    /* Negative control: enemy stepping on final desk (11,2) does NOT trigger AREA reward! */
    enemy->xPos = 11;
    enemy->yPos = 2;
    gActiveUnit = enemy;
    n = RunMiscWaitEvents(msgs, 16);
    EXPECT(n == 0 && !CheckFlag(EVFLAG_TMP(22)) && !CheckFlag(EVFLAG_TMP(24)));

    /* Blue Amelia steps on final desk (11,2) -> Energy Ring granted via GIVEITEMTO, WISH=1, LETTERS_ALL still 0! */
    amelia->xPos = 11;
    amelia->yPos = 2;
    gActiveUnit = amelia;
    n = RunMiscWaitEvents(msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH05X_LETTERS_ALL));
    EXPECT(TestUnitHasItemId(amelia, ITEM_BOOSTER_POW));
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_WISH, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* Suspend mid-CH05X and reload: EVFLAG_TMP(24) and Energy Ring must survive! */
    PrepareUnitsForHostSave();
    WriteSuspendSave(SAVE_ID_SUSPEND);
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(CheckFlag(EVFLAG_TMP(24)));
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL && TestUnitHasItemId(amelia, ITEM_BOOSTER_POW));
        gActiveUnit = amelia;
    }

    /* Read Letter A via StartAvailableChestTileEvent(3,2) -> LETTERS_ALL still 0 (B unread)! */
    StartAvailableChestTileEvent(3, 2);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh05x_LetterA);
    ExecuteTestEventScript((const EventScr *)sLastCalledEvent, msgs, 16);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTER_A, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* Read Letter B via House (7,8) -> now all 3 reads occurred (Final -> A -> B) -> LETTERS_ALL == 1! */
    n = RunLocationScriptAt(7, 8, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH05X_LETTER_B));
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTER_B, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Chest (10,9) via StartAvailableTileEvent -> +1000G one-shot! */
    goldBefore = gPlaySt.partyGoldAmount;
    StartAvailableTileEvent(10, 9);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh05x_OpenChest);
    ExecuteTestEventScript((const EventScr *)sLastCalledEvent, msgs, 16);
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    StartAvailableChestTileEvent(10, 9); /* already opened! */
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);

    /* Production DefeatAll trigger (4971875764):
     *   - Negative control: while any enemy remains alive, RunMiscWaitEvents must NOT fire
     *     DefeatAll, advance the chapter, or record GRADO_FLAG_CH05X_CLEAR.
     *   - Positive control: once all Red enemies are defeated, RunMiscWaitEvents fires
     *     DefeatAll(EventScr_GradoCh05x_Ending), transitions to CH06, and sets CLEAR == 1. */
    sLastNextChapter = -1;
    EXPECT(CountFaction(FACTION_RED) > 0);
    RunMiscWaitEvents(msgs, 16);
    EXPECT(!CheckFlag(EVFLAG_WIN));
    EXPECT(sLastNextChapter == -1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_CLEAR, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    {
        int ei;
        for (ei = FACTION_RED + 1; ei < FACTION_RED + 0x40; ei++)
        {
            struct Unit * red = GetUnit(ei);
            if (red != NULL && red->pCharacterData != NULL)
                ClearUnit(red);
        }
    }
    EXPECT(CountFaction(FACTION_RED) == 0);
    RunMiscWaitEvents(msgs, 16);
    EXPECT(CheckFlag(EVFLAG_WIN));
    EXPECT(sLastNextChapter == GRADO_CHAPTER_CH06);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_CLEAR, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Forward order A -> B -> Final also sets LETTERS_ALL only on the 3rd read! */
    ResetTestWorld(GRADO_CHAPTER_CH05X, 0, 1);
    GradoCh05x_ReadLetterA();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    GradoCh05x_ReadLetterB();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    GradoCh05x_ReadFinalLetter();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
}

/* TEST-CH06-MAIN: 4 returning envoys, Mend GIVEITEMTO, visible non-skippable CHOICE-RENAIS
 * select->cancel(No)->select->cancel(B)->re-select->confirm loop across all 3 branches, MNC2(CH07), SRAM! */
static void RunTestCh06Main(void)
{
    u16 choice;

    /* Finding 1: Full CH-06 deployment table (>= 10 unique walkable slots). */
    VerifyFullDeploymentTable(&gGradoCh06Events, 10);

    for (choice = GRADO_RENAIS_FULL; choice <= GRADO_RENAIS_DECLINE; choice++)
    {
        u16 val = 0;
        u16 msgs[24];
        int n;
        u32 goldBefore;
        u32 expectedBonus = (choice == GRADO_RENAIS_FULL) ? 2000u : (choice == GRADO_RENAIS_LIMITED) ? 1000u : 0u;
        int finalIdx = (choice == GRADO_RENAIS_FULL) ? 0 : (choice == GRADO_RENAIS_LIMITED) ? 1 : 2;
        int cancelIdx = (finalIdx + 1) % 3;
        u16 expectConfirmMsg = (choice == GRADO_RENAIS_FULL) ? GRADO_MSG_CHOICE_CH06_RENAIS_FULL_CONFIRM
                             : (choice == GRADO_RENAIS_LIMITED) ? GRADO_MSG_CHOICE_CH06_RENAIS_LIMITED_CONFIRM
                             : GRADO_MSG_CHOICE_CH06_RENAIS_DECLINE_CONFIRM;
        u16 expectOutcomeMsg = (choice == GRADO_RENAIS_FULL) ? GRADO_MSG_SCN_CH06_CHOICE_RENAIS_FULL
                             : (choice == GRADO_RENAIS_LIMITED) ? GRADO_MSG_SCN_CH06_CHOICE_RENAIS_LIMITED
                             : GRADO_MSG_SCN_CH06_CHOICE_RENAIS_DECLINE;
        struct Unit * amelia;

        ResetTestWorld(GRADO_CHAPTER_CH06, 0, 1);
        ResetTestSram();
        GradoCh06_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_FRANZ) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_VANESSA) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_NEIMI) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_COLM) != NULL);

        /* South village (13,10) bytecode awards Mend staff via GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)! */
        gActiveUnit = amelia;
        n = RunLocationScriptAt(16, 14, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_VILLAGE_SOUTH));
        EXPECT(TestUnitHasItemId(amelia, ITEM_STAFF_MEND));

        /* Direct mid-cancel check: selecting FULL (+2000G) then canceling leaves gold & state untouched! */
        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh06_SelectPendingRenais(GRADO_RENAIS_FULL);
        EXPECT(GradoCh06_GetPendingRenais() == GRADO_RENAIS_FULL);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_UNSET);
        EXPECT(GradoCh06_ConfirmPendingRenais(FALSE) == FALSE);
        EXPECT(GradoCh06_GetPendingRenais() == GRADO_RENAIS_UNSET);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_UNSET);

        /* Finding 9: Simulate START-skipped faded state (evbit 2 + evbit 8) before CHOICE-RENAIS!
         * Queue:
         *   1) B-blocked on 3-way menu -> pick cancelIdx (NOT committed!)
         *   2) Confirm menu -> select No (item 1) -> loops back, gold & state untouched!
         *   3) Pick cancelIdx again -> Confirm menu -> press B (cancels!) -> loops back!
         *   4) Pick finalIdx -> Confirm menu -> select Yes (item 0) -> commits choice + gold! */
        sExecEvBits = (1u << 2) | (1u << 8);
        ResetMenuQueue();
        PushMenuBBlockedThenSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, cancelIdx);
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 1); /* No -> cancel */
        PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, cancelIdx);
        PushMenuBCancel(GRADO_MSG_CHOICE_CONFIRM_YES);   /* B -> cancel */
        PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, finalIdx);
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0); /* Yes -> confirm! */

        sLastNextChapter = -1;
        n = ExecuteTestEventScript(gGradoCh06Events.endingSceneEvents, msgs, 24);
        EXPECT(sMenuQueuePos == sMenuQueueLen && sMenuCallCount == 6);
        EXPECT(sExecFaduAtFirstMenu == 1 && sExecFaduCount >= 1);
        EXPECT((sExecEvBits & (1u << 2)) == 0);
        EXPECT(sBlendClearCount >= 1);
        EXPECT(gLCDControlBuffer.dispcnt.bg0_on == 1 && gLCDControlBuffer.dispcnt.obj_on == 1);
        EXPECT(sExecEvBitModCount == 2 && sExecEvBitModSeq[0] == 0x1 && sExecEvBitModSeq[1] == 0x0);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT));
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT_NO_FRANZ));
        EXPECT(TestHasMsg(msgs, n, expectConfirmMsg));
        EXPECT(TestHasMsg(msgs, n, expectOutcomeMsg));
        EXPECT(sLastNextChapter == GRADO_CHAPTER_CH07);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + expectedBonus);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == choice);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_ENVOY_SAFE, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        /* Second apply call is strictly idempotent (no double gold, no overwrite)! */
        GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_FULL);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + expectedBonus);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == choice);

        PrepareUnitsForHostSave();
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_ENVOY_SAFE, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }

    /* Round-4 Finding 4937006818: Franz-dead casualty-path regression (Vanessa/Neimi/Colm alive).
     * Ending MUST branch to GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT_NO_FRANZ (no FID_Franz!),
     * preserve the explicit 3-way CHOICE-RENAIS menu, and leave GRADO_FLAG_CH06_ENVOY_SAFE == 0. */
    {
        u16 val = 0;
        u16 msgs[24];
        int n;
        struct Unit * franz;

        ResetTestWorld(GRADO_CHAPTER_CH06, 0, 1);
        GradoCh06_InitOpeningState();
        franz = GetUnitFromCharId(GRADO_CHAR_FRANZ);
        EXPECT(franz != NULL);
        franz->state |= US_DEAD | US_HIDDEN;
        EXPECT(GradoCh06_IsFranzAlive() == FALSE);
        EXPECT(GradoCh06_AreEnvoysSafe() == FALSE);

        ResetMenuQueue();
        PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, 2); /* DECLINE */
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);            /* Yes */
        sLastNextChapter = -1;
        n = ExecuteTestEventScript(gGradoCh06Events.endingSceneEvents, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT_NO_FRANZ));
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT));
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_DECLINE));
        EXPECT(sLastNextChapter == GRADO_CHAPTER_CH07);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RENAIS_DECLINE);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_ENVOY_SAFE, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* Round-4 Finding 4937006644: All-envoys-lost save/reload negative control.
     * Even when Franz, Vanessa, Neimi, and Colm have all died, Amelia can seize the waystation
     * without softlock: CH06 clear and CHOICE-RENAIS succeed, no FID_Franz prompt plays,
     * and GRADO_FLAG_CH06_ENVOY_SAFE persists as 0 across Normal SRAM save/reload. */
    {
        static const u8 sEnvoyIds[4] = {
            GRADO_CHAR_FRANZ, GRADO_CHAR_VANESSA, GRADO_CHAR_NEIMI, GRADO_CHAR_COLM,
        };
        u16 val = 0;
        u16 msgs[24];
        int i, n;
        u32 goldBefore;

        ResetTestWorld(GRADO_CHAPTER_CH06, 0, 1);
        ResetTestSram();
        GradoCh06_InitOpeningState();
        for (i = 0; i < 4; i++)
        {
            struct Unit * escort = GetUnitFromCharId(sEnvoyIds[i]);
            EXPECT(escort != NULL);
            escort->state |= US_DEAD | US_HIDDEN;
        }
        EXPECT(GradoCh06_IsFranzAlive() == FALSE);
        EXPECT(GradoCh06_AreEnvoysSafe() == FALSE);

        goldBefore = gPlaySt.partyGoldAmount;
        ResetMenuQueue();
        PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, 1); /* LIMITED */
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);            /* Yes */
        sLastNextChapter = -1;
        n = ExecuteTestEventScript(gGradoCh06Events.endingSceneEvents, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT_NO_FRANZ));
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT));
        EXPECT(sLastNextChapter == GRADO_CHAPTER_CH07);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000u);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RENAIS_LIMITED);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_ENVOY_SAFE, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        PrepareUnitsForHostSave();
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RENAIS_LIMITED);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_ENVOY_SAFE, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 0);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }
}

/* TEST-CH07-MAIN: GetEnemyBossUnit() -> Delvin priority, Normal/Hard LoadChapterTraps ballistae,
 * active-vs-retired Amelia-talk-first -> Cormag-talk-succeeds regression, Oran squadron stand-down,
 * deferred post-combat Baldric withdrawal (pClassData intact during combat, ClearUnit in AFEV), MNC2(CH08)! */
static void RunTestCh07Main(void)
{
    struct Unit * amelia;
    struct Unit * cormag;
    struct Unit * baldric;
    struct Unit * boss;
    u16 msgs[16];
    int n;
    u16 val = 0;

    /* Finding 1: Full CH-07 deployment table (>= 10 unique walkable slots). */
    VerifyFullDeploymentTable(&gGradoCh07Events, 10);

    ResetTestWorld(GRADO_CHAPTER_CH07, 0, 1);
    n = ExecuteTestEventScript(gGradoCh07Events.beginningSceneEvents, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_NARRATION));
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_TALK));
    EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_TALK_CORMAG_RETIRED));
    EXPECT(GradoCh07_IsCormagActive() == TRUE);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    EXPECT(amelia != NULL && cormag != NULL && baldric != NULL);

    /* Round-5 Finding 4937651841: Oran (CHARACTER_AIAS), Baldric, and Delvin all carry CA_BOSS,
     * so Delvin MUST be loaded first in sGradoCh07Enemies and returned by real GetEnemyBossUnit()! */
    EXPECT(GetUnitFromCharId(GRADO_CHAR_NPC_CH07_ORAN) != NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_BOSS_CH07_DELVIN) != NULL);
    boss = GetEnemyBossUnit();
    EXPECT(boss != NULL && boss->pCharacterData != NULL);
    EXPECT(boss->pCharacterData->number == GRADO_CHAR_BOSS_CH07_DELVIN);

    /* Round-5 Finding 4937651938: LoadChapterTraps() creates the two CH-07 ballistae at the
     * exact emplacement archer coordinates (5,2) and (11,2) in BOTH Normal and Hard modes
     * (zero duplicate traps on Hard), GetBallistaItemAt() returns non-zero ITEM_BALLISTA_REGULAR,
     * and both emplacement archers can ride and operate them! */
    {
        static const int sEmplacements[2][2] = { { 7, 2 }, { 13, 2 } };
        int hardMode;
        for (hardMode = 0; hardMode <= 1; hardMode++)
        {
            int trapCount = 0;
            int t, e, uIdx;
            u8 savedBits = gPlaySt.chapterStateBits;

            gPlaySt.chapterStateBits = hardMode ? PLAY_FLAG_HARD : 0;
            ClearTraps();
            LoadChapterTraps();
            for (t = 0; t < TRAP_MAX_COUNT; t++)
            {
                if (GetTrap(t)->type == TRAP_NONE)
                    break;
                trapCount++;
            }
            EXPECT(trapCount == 2);
            for (e = 0; e < 2; e++)
            {
                int bx = sEmplacements[e][0];
                int by = sEmplacements[e][1];
                int bItem = GetBallistaItemAt(bx, by);
                int foundArcher = 0;

                EXPECT(bItem != 0);
                EXPECT(GetItemIndex(bItem) == ITEM_BALLISTA_REGULAR);
                EXPECT(GetItemUses(bItem) == 5);
                for (uIdx = FACTION_RED + 1; uIdx < FACTION_PURPLE; uIdx++)
                {
                    struct Unit * arch = GetUnit(uIdx);
                    if (arch != NULL && arch->pCharacterData != NULL
                        && arch->xPos == bx && arch->yPos == by)
                    {
                        EXPECT(arch->pClassData->number == CLASS_ARCHER);
                        EXPECT((UNIT_CATTRIBUTES(arch) & CA_BALLISTAE) != 0);
                        RideBallista(arch);
                        EXPECT((arch->state & US_IN_BALLISTA) != 0);
                        EXPECT(GetRiddenBallistaAt(bx, by) != NULL);
                        EXPECT(GetTrap(arch->ballistaIndex)->extra == ITEM_BALLISTA_REGULAR);
                        TryRemoveUnitFromBallista(arch);
                        foundArcher = 1;
                        break;
                    }
                }
                EXPECT(foundArcher == 1);
            }
            /* Negative control: Delvin's non-ballista fort (8,3) has no ballista trap. */
            EXPECT(GetBallistaItemAt(10, 3) == 0);
            gPlaySt.chapterStateBits = savedBits;
        }
    }

    /* Finding 2 & Round-5 Finding 4937651896: Amelia talks to Falk while Cormag is alive and NOT retired!
     * Must play the neutral wrong-speaker refusal (GRADO_MSG_SCN_CH07_TALK_FALK_FAIL, NOT the
     * Cormag-retired dialogue), clear pre-set EVFLAG_TMP(21), and leave Falk recruitable by Cormag! */
    EXPECT(HasCharTalkEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_FALK) == 1);
    gActiveUnit = amelia;
    n = RunCharTalkEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_FALK, msgs, 16);
    EXPECT(n == 1 && msgs[0] == GRADO_MSG_SCN_CH07_TALK_FALK_FAIL);
    EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_TALK_FALK_FAIL_CORMAG_RETIRED));
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_GREEN);
    EXPECT(!CheckFlag(EVFLAG_TMP(21)));
    EXPECT(HasCharTalkEvent(GRADO_CHAR_CORMAG, GRADO_CHAR_FALK) == 1);

    /* Now active Cormag talks to Falk via REAL sGradoCh07CharEvents -> recruits Falk! */
    gActiveUnit = cormag;
    n = RunCharTalkEvent(GRADO_CHAR_CORMAG, GRADO_CHAR_FALK, msgs, 16);
    EXPECT(n == 1 && msgs[0] == GRADO_MSG_SCN_CH07_TALK_FALK_CORMAG);
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_BLUE);
    EXPECT(CheckFlag(EVFLAG_TMP(21)));
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_FALK, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(HasCharTalkEvent(GRADO_CHAR_CORMAG, GRADO_CHAR_FALK) == 0);

    /* Cormag -> Oran talk via REAL sGradoCh07CharEvents stands down Oran's squadron! */
    n = RunCharTalkEvent(GRADO_CHAR_CORMAG, GRADO_CHAR_NPC_CH07_ORAN, msgs, 16);
    EXPECT(n == 1 && msgs[0] == GRADO_MSG_SCN_CH07_TALK_ORAN_CORMAG);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_GUARD_KEPT, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Finding 3 regression: Lethal combat hit on Baldric triggers EventScr_GradoCh07_BaldricWithdraw
     * inside DisplayDefeatTalkForPid BEFORE BattleApplyGameStateUpdates -> UnitCheckStatCaps!
     * pCharacterData and pClassData MUST remain non-NULL right after the defeat event;
     * actual ClearUnit runs in post-combat AFEV on sGradoCh07MiscEvents! */
    baldric->curHP = 0;
    DisplayDefeatTalkForPid(GRADO_CHAR_BALDRIC);
    EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh07_BaldricWithdraw);
    n = ExecuteTestEventScript((const EventScr *)sLastBattleEvent, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_BALDRIC_WITHDRAW));
    EXPECT(baldric->pCharacterData != NULL && baldric->pClassData != NULL);
    EXPECT(CheckFlag(EVFLAG_TMP(19)) && CheckFlag(EVFLAG_TMP(23)));
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_BALDRIC_GONE, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Post-combat AFEV runs CleanupBaldric -> Baldric cleanly removed after combat finalization! */
    RunMiscWaitEvents(msgs, 16);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL);
    EXPECT(baldric->pCharacterData == NULL && baldric->pClassData == NULL);
    EXPECT(!CheckFlag(EVFLAG_TMP(23)) && CheckFlag(EVFLAG_TMP(24)));

    /* Defeating Delvin triggers Ending via EVFLAG_DEFEAT_BOSS AFEV -> MNC2(GRADO_CHAPTER_CH08)! */
    sLastNextChapter = -1;
    SetFlag(EVFLAG_DEFEAT_BOSS);
    n = RunMiscWaitEvents(msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_END_01_KEPT));
    EXPECT(sLastNextChapter == GRADO_CHAPTER_CH08);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_CLEAR, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Round-4 Finding 4937006908 & Round-5 Finding 4937651896: Cormag-retired opening & Falk talk.
     * When GRADO_STATE_RETREAT_CORMAG is set, CH-07 opening branches to TALK_CORMAG_RETIRED,
     * Cormag stays undeployable, AND Amelia talking to Falk branches to the Cormag-retired
     * refusal (GRADO_MSG_SCN_CH07_TALK_FALK_FAIL_CORMAG_RETIRED, NOT the active-Cormag refusal)! */
    ResetTestWorld(GRADO_CHAPTER_CH07, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH07, 1);
    n = ExecuteTestEventScript(gGradoCh07Events.beginningSceneEvents, msgs, 16);
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_NARRATION));
    EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_TALK_CORMAG_RETIRED));
    EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_TALK));
    EXPECT(GradoCh07_IsCormagActive() == FALSE);
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    EXPECT(cormag != NULL && (cormag->state & (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED)) == (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED));
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    gActiveUnit = amelia;
    n = RunCharTalkEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_FALK, msgs, 16);
    EXPECT(n == 1 && msgs[0] == GRADO_MSG_SCN_CH07_TALK_FALK_FAIL_CORMAG_RETIRED);
    EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_TALK_FALK_FAIL));
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_GREEN);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_FALK, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 0);
}

/* TEST-CH08-MAIN: Halric recruit, StartAvailableChestTileEvent(16,3), deferred post-combat Krahl
 * withdrawal, Master Seal GIVEITEMTO, visible non-skippable CHOICE-SALTROAD select->cancel->confirm,
 * MNC2(CHAPTER_E_9), Suspend & Normal SRAM, localized titles 0..9! */
static void RunTestCh08Main(void)
{
    u16 choice;
    u32 titleBuf[64 * 8];
    int tid;

    /* Finding 1: Full CH-08 deployment table (>= 10 unique walkable slots). */
    VerifyFullDeploymentTable(&gGradoCh08Events, 10);

    for (choice = GRADO_SALTROAD_SUPPRESS; choice <= GRADO_SALTROAD_AUTONOMY; choice++)
    {
        u16 val = 0;
        u16 msgs[24];
        int n;
        struct Unit * krahl;
        struct Unit * amelia;
        u32 goldBefore;
        int finalIdx = (choice == GRADO_SALTROAD_SUPPRESS) ? 0 : (choice == GRADO_SALTROAD_CONCEDE) ? 1 : 2;
        int cancelIdx = (finalIdx + 1) % 3;
        u16 expectConfirmMsg = (choice == GRADO_SALTROAD_SUPPRESS) ? GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_CONFIRM
                             : (choice == GRADO_SALTROAD_CONCEDE) ? GRADO_MSG_CHOICE_CH08_SALTROAD_CONCEDE_CONFIRM
                             : GRADO_MSG_CHOICE_CH08_SALTROAD_AUTONOMY_CONFIRM;
        u16 expectOutcomeMsg = (choice == GRADO_SALTROAD_SUPPRESS) ? GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_SUPPRESS
                             : (choice == GRADO_SALTROAD_CONCEDE) ? GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_CONCEDE
                             : GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_AUTONOMY;

        ResetTestWorld(GRADO_CHAPTER_CH08, 0, 1);
        ResetTestSram();
        GradoCh08_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        gActiveUnit = amelia;

        /* Recruit Halric via REAL sGradoCh08CharEvents bytecode! */
        n = RunCharTalkEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_HALRIC, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_TALK_HALRIC));
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_HALRIC)) == FACTION_BLUE);

        /* Desert Customs Side-House (16,3) + Salt Road Village (8,10) bytecode! */
        goldBefore = gPlaySt.partyGoldAmount;
        n = RunLocationScriptAt(18, 5, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_CHEST));
        n = RunLocationScriptAt(10, 12, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_VILLAGE));
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1800);

        /* Finding 3 regression: Lethal combat hit on Krahl keeps pClassData/pCharacterData valid
         * during DisplayDefeatTalkForPid; post-combat AFEV clears Krahl cleanly! */
        krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
        EXPECT(krahl != NULL);
        krahl->curHP = 0;
        DisplayDefeatTalkForPid(GRADO_CHAR_KRAHL);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh08_KrahlWithdraw);
        n = ExecuteTestEventScript((const EventScr *)sLastBattleEvent, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_KRAHL_WITHDRAW));
        EXPECT(krahl->pCharacterData != NULL && krahl->pClassData != NULL);
        EXPECT(CheckFlag(EVFLAG_TMP(19)) && CheckFlag(EVFLAG_TMP(24)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH08_KRAHL_GONE, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        RunMiscWaitEvents(msgs, 24);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_KRAHL) == NULL);
        EXPECT(krahl->pCharacterData == NULL && krahl->pClassData == NULL);
        EXPECT(!CheckFlag(EVFLAG_TMP(24)) && CheckFlag(EVFLAG_TMP(25)));

        /* Direct mid-cancel check: selecting pending choice then canceling leaves GRADO_STATE_SALTROAD UNSET! */
        GradoCh08_SelectPendingSaltroad(GRADO_SALTROAD_SUPPRESS);
        EXPECT(GradoCh08_GetPendingSaltroad() == GRADO_SALTROAD_SUPPRESS);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_UNSET);
        EXPECT(GradoCh08_ConfirmPendingSaltroad(FALSE) == FALSE);
        EXPECT(GradoCh08_GetPendingSaltroad() == GRADO_SALTROAD_UNSET);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_UNSET);

        /* Finding 9: Execute REAL EventScr_GradoCh08_Ending bytecode (Master Seal GIVEITEMTO,
         * visible non-skippable CHOICE-SALTROAD select -> cancel(No) -> select -> cancel(B) ->
         * re-select -> confirm(Yes), +2000G taxpost, MNC2(CHAPTER_E_9))! */
        sExecEvBits = (1u << 2) | (1u << 8);
        ResetMenuQueue();
        PushMenuBBlockedThenSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, cancelIdx);
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 1); /* No -> cancel */
        PushMenuSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, cancelIdx);
        PushMenuBCancel(GRADO_MSG_CHOICE_CONFIRM_YES);   /* B -> cancel */
        PushMenuSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, finalIdx);
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0); /* Yes -> confirm */

        sLastNextChapter = -1;
        sExecGiveItemCount = 0;
        n = ExecuteTestEventScript(gGradoCh08Events.endingSceneEvents, msgs, 24);
        EXPECT(sMenuQueuePos == sMenuQueueLen && sMenuCallCount == 6);
        EXPECT(sExecFaduAtFirstMenu == 1 && sExecFaduCount >= 1);
        EXPECT((sExecEvBits & (1u << 2)) == 0);
        EXPECT(sBlendClearCount >= 1);
        EXPECT(gLCDControlBuffer.dispcnt.bg0_on == 1 && gLCDControlBuffer.dispcnt.obj_on == 1);
        EXPECT(sExecEvBitModCount == 2 && sExecEvBitModSeq[0] == 0x1 && sExecEvBitModSeq[1] == 0x0);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_TAXPOST));
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_PROMPT));
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_PROMPT_NO_HALRIC));
        EXPECT(CountUnitItemId(amelia, ITEM_MASTERSEAL) == 1);
        EXPECT(sExecGiveItemCount == 1);
        EXPECT(TestHasMsg(msgs, n, expectConfirmMsg));
        EXPECT(TestHasMsg(msgs, n, expectOutcomeMsg));
        EXPECT(sLastNextChapter == CHAPTER_E_9);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 3800); /* +2000 taxpost */

        /* Round-4 Finding 4937006995: Replaying the FULL completed CH-08 ending script
         * (both immediately AND after clearing chapter flags) MUST NOT grant duplicate
         * 2000G gold, MUST NOT grant a duplicate Master Seal, and MUST preserve choice! */
        ResetMenuQueue();
        PushMenuSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, cancelIdx);
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
        n = ExecuteTestEventScript(gGradoCh08Events.endingSceneEvents, msgs, 24);
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_TAXPOST));
        EXPECT(CountUnitItemId(amelia, ITEM_MASTERSEAL) == 1);
        EXPECT(sExecGiveItemCount == 1);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 3800);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == choice);

        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        ResetMenuQueue();
        PushMenuSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, cancelIdx);
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
        n = ExecuteTestEventScript(gGradoCh08Events.endingSceneEvents, msgs, 24);
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_TAXPOST));
        EXPECT(CountUnitItemId(amelia, ITEM_MASTERSEAL) == 1);
        EXPECT(sExecGiveItemCount == 1);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 3800);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == choice);

        PrepareUnitsForHostSave();
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH08_CONVOY_SAFE, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH08_CLEAR, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(CountUnitItemId(GetUnitFromCharId(GRADO_CHAR_AMELIA), ITEM_MASTERSEAL) == 1);
        }
    }

    /* Round-4 Finding 4937007077: Halric dies before Amelia seizes customs (both as unrecruited
     * green NPC AND after blue recruitment). Ending MUST branch to the absent/narration prompt
     * without FID_GradoHalric while preserving the explicit 3-way CHOICE-SALTROAD menu. */
    {
        int recruitedFirst;
        for (recruitedFirst = 0; recruitedFirst <= 1; recruitedFirst++)
        {
            u16 val = 0;
            u16 msgs[24];
            int n;
            struct Unit * amelia;
            struct Unit * halric;
            u16 targetChoice = recruitedFirst ? GRADO_SALTROAD_AUTONOMY : GRADO_SALTROAD_CONCEDE;
            int targetIdx = recruitedFirst ? 2 : 1;
            u32 goldBefore;

            ResetTestWorld(GRADO_CHAPTER_CH08, 0, 1);
            GradoCh08_InitOpeningState();
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            EXPECT(amelia != NULL);
            gActiveUnit = amelia;

            if (recruitedFirst)
            {
                RunCharTalkEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_HALRIC, msgs, 24);
                halric = GetUnitFromCharId(GRADO_CHAR_HALRIC);
                EXPECT(halric != NULL && UNIT_FACTION(halric) == FACTION_BLUE);
            }
            else
            {
                halric = GetUnitFromCharId(GRADO_CHAR_HALRIC);
                EXPECT(halric != NULL && UNIT_FACTION(halric) == FACTION_GREEN);
            }
            halric->state |= US_DEAD | US_HIDDEN;
            EXPECT(GradoCh08_IsHalricAlive() == FALSE);

            goldBefore = gPlaySt.partyGoldAmount;
            ResetMenuQueue();
            PushMenuSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, targetIdx);
            PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
            sLastNextChapter = -1;
            sExecGiveItemCount = 0;
            n = ExecuteTestEventScript(gGradoCh08Events.endingSceneEvents, msgs, 24);
            EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_PROMPT_NO_HALRIC));
            EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_PROMPT));
            EXPECT(CountUnitItemId(amelia, ITEM_MASTERSEAL) == 1 && sExecGiveItemCount == 1);
            EXPECT(gPlaySt.partyGoldAmount == goldBefore + 2000u);
            EXPECT(sLastNextChapter == CHAPTER_E_9);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == targetChoice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH08_CLEAR, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }

    /* Localized titles cover all 14 chapters (titleId 0..13), and titleId 14 returns FALSE. */
    for (tid = 0; tid <= 13; tid++)
    {
        memset(titleBuf, 0xA5, sizeof(titleBuf));
        EXPECT(GradoChapterTitle_RenderToBuffer(titleBuf, (u32)tid) == TRUE);
        EXPECT(titleBuf[0] == 0 && titleBuf[32 * 8] == 0);
    }
    EXPECT(GradoChapterTitle_RenderToBuffer(titleBuf, 22) == FALSE);
}

static void RunTestReviewRegressions(void)
{
    static const struct {
        u8 ch;
        const struct ChapterEventGroup * grp;
    } sM3Groups[] = {
        { GRADO_CHAPTER_CH05,  &gGradoCh05Events },
        { GRADO_CHAPTER_CH05X, &gGradoCh05xEvents },
        { GRADO_CHAPTER_CH06,  &gGradoCh06Events },
        { GRADO_CHAPTER_CH07,  &gGradoCh07Events },
        { GRADO_CHAPTER_CH08,  &gGradoCh08Events },
    };
    static const struct {
        u8 pid;
        enum GradoStateSymbol sym;
        u16 ch04FallbackMsg;
    } sCoreAxes[] = {
        { GRADO_CHAR_DUESSEL, GRADO_STATE_RETREAT_DUESSEL, GRADO_MSG_SCN_CH04_RETREAT_DUESSEL },
        { GRADO_CHAR_NATASHA, GRADO_STATE_RETREAT_NATASHA, GRADO_MSG_SCN_CH04_RETREAT_NATASHA },
        { GRADO_CHAR_KNOLL,   GRADO_STATE_RETREAT_KNOLL,   GRADO_MSG_SCN_CH04_RETREAT_KNOLL },
        { GRADO_CHAR_CORMAG,  GRADO_STATE_RETREAT_CORMAG,  GRADO_MSG_SCN_CH04_RETREAT_CORMAG },
    };
    static const struct {
        u8 ch;
        s8 x;
        s8 y;
        int expectId;
        const EventScr * expectEvent;
    } sScriptedChests[] = {
        { GRADO_CHAPTER_CH05,  8,  2,  0, EventScr_GradoCh05_OpenLyonBox },
        { GRADO_CHAPTER_CH05,  13, 1,  1, EventScr_GradoCh05_OpenChestElfire },
        { GRADO_CHAPTER_CH05,  13, 10, 2, EventScr_GradoCh05_OpenChestGold },
        { GRADO_CHAPTER_CH05X, 3,  2,  0, EventScr_GradoCh05x_LetterA },
        { GRADO_CHAPTER_CH05X, 10, 9,  1, EventScr_GradoCh05x_OpenChest },
    };
    static const struct {
        u8 ch;
        void (*initFn)(void);
        void (*reinforceFn)(int);
        int easyTurn;
        int normalTurn;
        int hardTurn2;
    } sDiffChapters[] = {
        { GRADO_CHAPTER_CH05,  GradoCh05_InitOpeningState,  GradoCh05_SpawnReinforceWave, 5, 4, 6 },
        { GRADO_CHAPTER_CH05X, GradoCh05x_InitOpeningState, NULL,                         0, 0, 0 },
        { GRADO_CHAPTER_CH06,  GradoCh06_InitOpeningState,  GradoCh06_SpawnReinforceWave, 0, 4, 0 },
        { GRADO_CHAPTER_CH07,  GradoCh07_InitOpeningState,  GradoCh07_SpawnReinforceWave, 0, 4, 0 },
        { GRADO_CHAPTER_CH08,  GradoCh08_InitOpeningState,  GradoCh08_SpawnReinforceWave, 0, 4, 0 },
    };
    int i, j;

    /* 1. Finding 4935865721: non-character special event hooks must be empty END_MAIN lists
     *    across all 5 M3 chapters, and calling select/dest/moved hooks in CH-05 never recruits Vera. */
    for (i = 0; i < (int)(sizeof(sM3Groups) / sizeof(sM3Groups[0])); i++)
    {
        const struct ChapterEventGroup * grp = sM3Groups[i].grp;
        const EventListScr * sel = (const EventListScr *)grp->specialEventsWhenUnitSelected;
        const EventListScr * dst = (const EventListScr *)grp->specialEventsWhenDestSelected;
        const EventListScr * mov = (const EventListScr *)grp->specialEventsAfterUnitMoved;
        const EventListScr * chr = (const EventListScr *)grp->characterBasedEvents;

        EXPECT(sel != NULL && dst != NULL && mov != NULL);
        EXPECT((sel[0] & 0xFFFFu) == EVT_LIST_CMD_END);
        EXPECT((dst[0] & 0xFFFFu) == EVT_LIST_CMD_END);
        EXPECT((mov[0] & 0xFFFFu) == EVT_LIST_CMD_END);
        if (chr != NULL && (chr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
        {
            EXPECT(sel != chr);
            EXPECT(dst != chr);
            EXPECT(mov != chr);
        }
    }
    ResetTestWorld(GRADO_CHAPTER_CH05, 0, 1);
    GradoCh05_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(TryCallSelectEvents() == 0);
    EXPECT(StartDestSelectedEvent() == 0);
    EXPECT(StartAfterUnitMovedEvent() == 0);
    EXPECT(sCallEventCount == 0 && !CheckFlag(EVFLAG_TMP(20)));
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_VERA)) == FACTION_GREEN);

    /* 2. Remapped CH-05 (slot 5) restores convoy & Supply access via both
     *    core IsVanillaCh5xIsolatedChapter() (GradoNative_HasConvoyAccess) and Grado override. */
    ResetTestWorld(GRADO_CHAPTER_CH05, 0, 1);
    GradoCh05_InitOpeningState();
    EXPECT(IsVanillaCh5xIsolatedChapter(GRADO_CHAPTER_CH05) == FALSE);
    EXPECT(GradoNative_HasConvoyAccess() == TRUE);
    EXPECT(HasConvoyAccess() == TRUE);
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(SupplyUsability(NULL, 0) == MENU_ENABLED);
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH05X;
    EXPECT(HasConvoyAccess() == TRUE);
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
    EXPECT(HasConvoyAccess() == TRUE);
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
    EXPECT(HasConvoyAccess() == TRUE);
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
    EXPECT(HasConvoyAccess() == TRUE);
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    EXPECT(IsVanillaConvoylessChapter(CHAPTER_L_PROLOGUE) == FALSE);
    EXPECT(GradoNative_HasConvoyAccess() == TRUE);
    EXPECT(HasConvoyAccess() == TRUE);
    EXPECT(SupplyUsability(NULL, 0) == MENU_ENABLED);
    gPlaySt.chapterIndex = CHAPTER_L_1;
    EXPECT(IsVanillaConvoylessChapter(CHAPTER_L_1) == FALSE);
    EXPECT(GradoNative_HasConvoyAccess() == TRUE);
    EXPECT(HasConvoyAccess() == TRUE);
    EXPECT(SupplyUsability(NULL, 0) == MENU_ENABLED);
    gPlaySt.chapterIndex = CHAPTER_CASTLE_FRELIA;
    EXPECT(IsVanillaConvoylessChapter(CHAPTER_CASTLE_FRELIA) == TRUE);
    EXPECT(GradoNative_HasConvoyAccess() == FALSE);
    EXPECT(HasConvoyAccess() == FALSE);

    /* 3. Finding 4935865878: REAL CheckBattleDefeatTalk(pid) gate succeeds for all 4 core axes
     *    in CH-05..CH-08 and reaches DisplayDefeatTalkForPid -> GRADO_STATE_RETREAT_* without Game Over. */
    for (i = 0; i < (int)(sizeof(sM3Groups) / sizeof(sM3Groups[0])); i++)
    {
        u8 ch = sM3Groups[i].ch;
        for (j = 0; j < (int)(sizeof(sCoreAxes) / sizeof(sCoreAxes[0])); j++)
        {
            static const struct UnitDefinition oneBlue[2] = {
                { .charIndex = 0, .classIndex = CLASS_CAVALIER, .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 2, .yPosition = 2 },
                { 0 },
            };
            struct UnitDefinition udef[2];
            u16 val = 0;

            ResetTestWorld(ch, 0, 1);
            udef[0] = oneBlue[0];
            udef[0].charIndex = sCoreAxes[j].pid;
            udef[1] = oneBlue[1];
            LoadUnits(udef);
            EXPECT(CheckBattleDefeatTalk(sCoreAxes[j].pid) == 1);
            DisplayDefeatTalkForPid(sCoreAxes[j].pid);
            EXPECT(sLastBattleQuoteMsg == sCoreAxes[j].ch04FallbackMsg);
            EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
            EXPECT(GradoState_ReadSymbol(sCoreAxes[j].sym, ch, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
        /* Amelia still triggers Game Over through CheckBattleDefeatTalk in M3. */
        ResetTestWorld(ch, 0, 1);
        {
            struct UnitDefinition amDef[2] = {
                { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 2, .yPosition = 2 },
                { 0 },
            };
            LoadUnits(amDef);
        }
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_AMELIA) == 1);
        DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER));
    }
    /* Chapter-specific CH-00 entry stays ahead of the 0xFF wildcard. */
    ResetTestWorld(CHAPTER_L_PROLOGUE, 0, 1);
    {
        struct UnitDefinition duDef[2] = {
            { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 8, .xPosition = 2, .yPosition = 4 },
            { 0 },
        };
        LoadUnits(duDef);
    }
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_DUESSEL) == 1);
    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
    EXPECT(sLastBattleQuoteMsg == GRADO_MSG_SCN_CH00_RETREAT_DUESSEL);

    /* 4. Finding 4935865941: all 6 scripted chest coordinates expose valid MapChange entries
     *    mapping TERRAIN_CHEST_FULL (0x0084) -> TERRAIN_CHEST_EMPTY (0x0004), and collecting
     *    each chest invokes CallTileChangeEvent once and flips the tile. */
    for (i = 0; i < (int)(sizeof(sScriptedChests) / sizeof(sScriptedChests[0])); i++)
    {
        const struct MapChange * mc;
        int found = 0;

        ResetTestWorld(sScriptedChests[i].ch, 0, 1);
        sTestBmMapBaseTileRows[sScriptedChests[i].y][sScriptedChests[i].x] = 0x0084;
        sTestBmMapTerrainRows[sScriptedChests[i].y][sScriptedChests[i].x] = TERRAIN_CHEST_FULL;

        mc = (const struct MapChange *)GetChapterMapChangesPointer(sScriptedChests[i].ch);
        EXPECT(mc != NULL);
        while (mc->id >= 0)
        {
            if (mc->xOrigin == sScriptedChests[i].x && mc->yOrigin == sScriptedChests[i].y)
            {
                EXPECT(mc->id == sScriptedChests[i].expectId);
                EXPECT(mc->xSize == 1 && mc->ySize == 1);
                EXPECT(mc->data != NULL && *(const u16 *)mc->data == 0x0004);
                found = 1;
            }
            ++mc;
        }
        EXPECT(found == 1);
        EXPECT(GetMapChangeIdAt(sScriptedChests[i].x, sScriptedChests[i].y) == sScriptedChests[i].expectId);
        EXPECT(GetMapChangeIdAt(0, 0) == -1);

        StartAvailableChestTileEvent(sScriptedChests[i].x, sScriptedChests[i].y);
        EXPECT(sTileChangeCallCount == 1);
        EXPECT(sLastTileChangeId == sScriptedChests[i].expectId);
        EXPECT(sCallEventCount == 1 && sLastCalledEvent == (const u16 *)sScriptedChests[i].expectEvent);
        EXPECT(sTestBmMapBaseTileRows[sScriptedChests[i].y][sScriptedChests[i].x] == 0x0004);
        EXPECT(sTestBmMapTerrainRows[sScriptedChests[i].y][sScriptedChests[i].x] == TERRAIN_CHEST_EMPTY);

        /* Repeat on an already-opened chest must not fire another tile change or event. */
        StartAvailableTileEvent(sScriptedChests[i].x, sScriptedChests[i].y);
        EXPECT(sTileChangeCallCount == 1 && sCallEventCount == 1);
    }

    /* 5. Finding 4935866009: Easy (-malus), Normal (0), and Hard (+bonus) apply ONCE to all
     *    initial enemies and newly spawned reinforcements across CH-05..CH-08 with zero double-scaling! */
    for (i = 0; i < (int)(sizeof(sDiffChapters) / sizeof(sDiffChapters[0])); i++)
    {
        int mode;
        for (mode = 0; mode < 3; mode++)
        {
            u8 bits = (mode == 2) ? PLAY_FLAG_HARD : 0;
            u8 ctrl = (mode == 0) ? 0 : 1;
            const struct ROMChapterData * romCh = GetROMChapterStruct(sDiffChapters[i].ch);
            int expectedDelta = (mode == 0) ? -(int)romCh->easyModeLevelMalus
                              : (mode == 2) ? (int)romCh->difficultModeLevelBonus
                              : -(int)romCh->normalModeLevelMalus;
            int initialCount;
            int slot;

            ResetTestWorld(sDiffChapters[i].ch, bits, ctrl);
            sDiffChapters[i].initFn();
            initialCount = CountFaction(FACTION_RED);
            EXPECT(initialCount > 0);
            EXPECT(sBonusLevelCalls == ((expectedDelta == 0) ? 0 : initialCount));
            for (slot = FACTION_RED + 1; slot < FACTION_PURPLE; slot++)
            {
                struct Unit * u = GetUnit(slot);
                if (u != NULL && u->pCharacterData != NULL)
                    EXPECT(u->pow == (s8)(10 + expectedDelta));
            }

            if (sDiffChapters[i].reinforceFn != NULL)
            {
                int turn = (mode == 0) ? sDiffChapters[i].easyTurn : sDiffChapters[i].normalTurn;
                if (turn > 0)
                {
                    int beforeCount = CountFaction(FACTION_RED);
                    int beforeCalls = sBonusLevelCalls;
                    int afterCount;

                    sDiffChapters[i].reinforceFn(turn);
                    afterCount = CountFaction(FACTION_RED);
                    EXPECT(afterCount > beforeCount);
                    EXPECT(sBonusLevelCalls - beforeCalls
                        == ((expectedDelta == 0) ? 0 : (afterCount - beforeCount)));
                    for (slot = FACTION_RED + 1; slot < FACTION_PURPLE; slot++)
                    {
                        struct Unit * u = GetUnit(slot);
                        if (u != NULL && u->pCharacterData != NULL)
                            EXPECT(u->pow == (s8)(10 + expectedDelta));
                    }
                }
                if (mode == 2 && sDiffChapters[i].hardTurn2 > 0)
                {
                    int beforeCount = CountFaction(FACTION_RED);
                    int beforeCalls = sBonusLevelCalls;
                    int afterCount;

                    sDiffChapters[i].reinforceFn(sDiffChapters[i].hardTurn2);
                    afterCount = CountFaction(FACTION_RED);
                    EXPECT(afterCount > beforeCount);
                    EXPECT(sBonusLevelCalls - beforeCalls == (afterCount - beforeCount));
                    for (slot = FACTION_RED + 1; slot < FACTION_PURPLE; slot++)
                    {
                        struct Unit * u = GetUnit(slot);
                        if (u != NULL && u->pCharacterData != NULL)
                            EXPECT(u->pow == (s8)(10 + expectedDelta));
                    }
                }
            }
        }
    }
}

static void VerifyDestinationChapterIsStory(
    u8 expectedChapter,
    const struct ChapterEventGroup * expectedGroup,
    u8 prevNode,
    u8 activeNode)
{
    EXPECT(sLastNextChapter == (int)expectedChapter);
    EXPECT(gGMData.nodes[prevNode].state == GM_NODE_STATE_VALID);
    EXPECT(gGMData.nodes[activeNode].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));
    EXPECT(gGMData.units[0].location == activeNode);

    TransitionChapterPreservingWorldMap(expectedChapter);
    {
        int ci;
        for (ci = FACTION_GREEN + 1; ci < FACTION_PURPLE; ci++)
            ClearUnit(GetUnit(ci));
    }
    EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);
    if (expectedGroup != NULL)
    {
        CallBeginningEvents();
        EXPECT(sCallEventCount == 1);
        EXPECT(sLastCalledEvent == (const u16 *)expectedGroup->beginningSceneEvents);
        EXPECT(sLastCalledEvent != (const u16 *)EventScr_SkirmishCommonBeginning);

        CallEndEvent();
        EXPECT(sCallEventCount == 2);
        EXPECT(sLastCalledEvent == (const u16 *)expectedGroup->endingSceneEvents);
        EXPECT(sLastCalledEvent != (const u16 *)EventScr_SkirmishCommonEnd);
    }
}

/* Findings 4936434377 & 4936434500: production-backed world-map transitions across BOTH
 * gaiden paths (CH-04 -> CH-05 -> CH-06 locked AND CH-04 -> CH-05 -> CH-05X -> CH-06 unlocked
 * -> CH-07 -> CH-08 -> CH-09), real GetBattleMapKind() / CallBeginningEvents() / CallEndEvent(),
 * real bmsave-gmap.c SRAM persistence, and negative controls proving omitted gGMData updates
 * classify as BATTLEMAP_KIND_SKIRMISH and dispatch EventScr_SkirmishCommonBeginning. */
static void RunTestM3WorldMapTransitions(void)
{
    static const struct {
        u8 staleNode;
        u8 destChapter;
        const struct ChapterEventGroup * destGroup;
    } sSkippedNodeControls[] = {
        { NODE_ZAHA_WOODS,   GRADO_CHAPTER_CH05X, &gGradoCh05xEvents },
        { NODE_SERAFEW,      GRADO_CHAPTER_CH06,  &gGradoCh06Events },
        { NODE_ADLAS_PLAINS, GRADO_CHAPTER_CH07,  &gGradoCh07Events },
        { NODE_RENVALL_07,   GRADO_CHAPTER_CH08,  &gGradoCh08Events },
        { NODE_RENVALL_08,   CHAPTER_E_9,         NULL },
    };
    u16 msgs[24];
    int i;

    /* 1. Locked Gaiden path: CH-04 -> CH-05 (locked) -> CH-06 -> CH-07 -> CH-08 -> CH-09. */
    ResetTestWorld(CHAPTER_L_4, 0, 1);
    GradoCh04_InitOpeningState();
    ExecuteTestEventScript(gGradoCh04Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH05, &gGradoCh05Events, NODE_ZAHA_WOODS, NODE_SERAFEW);

    GradoCh05_InitOpeningState();
    ExecuteTestEventScript(gGradoCh05Events.endingSceneEvents, msgs, 24);
    EXPECT(gGMData.nodes[NODE_ZAHA_WOODS].state == GM_NODE_STATE_VALID);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH06, &gGradoCh06Events, NODE_SERAFEW, NODE_ADLAS_PLAINS);

    GradoCh06_InitOpeningState();
    ResetMenuQueue();
    PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, 1);
    PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
    ExecuteTestEventScript(gGradoCh06Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH07, &gGradoCh07Events, NODE_ADLAS_PLAINS, NODE_RENVALL_07);

    GradoCh07_InitOpeningState();
    ExecuteTestEventScript(gGradoCh07Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH08, &gGradoCh08Events, NODE_RENVALL_07, NODE_RENVALL_08);

    GradoCh08_InitOpeningState();
    ResetMenuQueue();
    PushMenuSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, 1);
    PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
    ExecuteTestEventScript(gGradoCh08Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(CHAPTER_E_9, NULL, NODE_RENVALL_08, NODE_PORT_KIRIS);

    /* 2. Unlocked Gaiden path: CH-04 -> CH-05 (unlocked) -> CH-05X -> CH-06 -> CH-07 -> CH-08 -> CH-09,
     *    including real Normal SRAM save/load round-trip via bmsave-gmap.c! */
    ResetTestWorld(CHAPTER_L_4, 0, 1);
    ResetTestSram();
    GradoCh04_InitOpeningState();
    ExecuteTestEventScript(gGradoCh04Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH05, &gGradoCh05Events, NODE_ZAHA_WOODS, NODE_SERAFEW);

    GradoCh05_InitOpeningState();
    GradoCh05_SalvageLyonBox();
    ExecuteTestEventScript(gGradoCh05Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH05X, &gGradoCh05xEvents, NODE_ZAHA_WOODS, NODE_SERAFEW);

    PrepareUnitsForHostSave();
    WriteGameSave(SAVE_ID_GAME0);
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gGMData, 0, sizeof(gGMData));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(gPlaySt.chapterIndex == GRADO_CHAPTER_CH05X);
        EXPECT(gGMData.nodes[NODE_SERAFEW].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));
        EXPECT(gGMData.units[0].location == NODE_SERAFEW);
        EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);
        sCallEventCount = 0;
        sLastCalledEvent = NULL;
        CallBeginningEvents();
        EXPECT(sCallEventCount == 1 && sLastCalledEvent == (const u16 *)gGradoCh05xEvents.beginningSceneEvents);
    }

    GradoCh05x_InitOpeningState();
    ExecuteTestEventScript(gGradoCh05xEvents.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH06, &gGradoCh06Events, NODE_SERAFEW, NODE_ADLAS_PLAINS);

    GradoCh06_InitOpeningState();
    ResetMenuQueue();
    PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, 0);
    PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
    ExecuteTestEventScript(gGradoCh06Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH07, &gGradoCh07Events, NODE_ADLAS_PLAINS, NODE_RENVALL_07);

    GradoCh07_InitOpeningState();
    ExecuteTestEventScript(gGradoCh07Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH08, &gGradoCh08Events, NODE_RENVALL_07, NODE_RENVALL_08);

    GradoCh08_InitOpeningState();
    ResetMenuQueue();
    PushMenuSelect(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, 2);
    PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
    ExecuteTestEventScript(gGradoCh08Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(CHAPTER_E_9, NULL, NODE_RENVALL_08, NODE_PORT_KIRIS);

    /* 3. Direct CH-05 entry with blank gGMData (e.g. direct launch) -> unlocked -> CH-05X still STORY. */
    ResetTestWorldRaw(GRADO_CHAPTER_CH05, 0, 1);
    EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);
    GradoCh05_InitOpeningState();
    GradoCh05_SalvageLyonBox();
    ExecuteTestEventScript(gGradoCh05Events.endingSceneEvents, msgs, 24);
    VerifyDestinationChapterIsStory(GRADO_CHAPTER_CH05X, &gGradoCh05xEvents, NODE_ZAHA_WOODS, NODE_SERAFEW);

    /* 4. Negative control: skipping the gGMData update leaves the prior node active so real
     *    GetBattleMapKind() classifies EVERY destination chapter as BATTLEMAP_KIND_SKIRMISH
     *    and CallBeginningEvents() / CallEndEvent() route to stock skirmish scripts! */
    for (i = 0; i < (int)(sizeof(sSkippedNodeControls) / sizeof(sSkippedNodeControls[0])); i++)
    {
        ResetTestWorldRaw(sSkippedNodeControls[i].destChapter, 0, 1);
        gGMData.nodes[sSkippedNodeControls[i].staleNode].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
        gGMData.units[0].location = sSkippedNodeControls[i].staleNode;

        EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH);
        if (sSkippedNodeControls[i].destGroup != NULL)
        {
            CallBeginningEvents();
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_SkirmishCommonBeginning);
            EXPECT(sLastCalledEvent != (const u16 *)sSkippedNodeControls[i].destGroup->beginningSceneEvents);

            CallEndEvent();
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_SkirmishCommonEnd);
            EXPECT(sLastCalledEvent != (const u16 *)sSkippedNodeControls[i].destGroup->endingSceneEvents);
        }
    }
}

/* Finding 4936434561: all 5 M3 ROMChapterData records populate non-NULL internalName and nonzero
 * mapEventDataId so real DebugToolsSelector_IsChapterAvailable() and DebugTools_GetLaunchTarget()
 * expose every playable M3 chapter. */
static void RunTestDebugToolsChapterAvailability(void)
{
    static const struct {
        u8 ch;
        const char * expectName;
        u8 expectEventId;
        u8 expectGmapEventId;
    } sM3Chapters[] = {
        { GRADO_CHAPTER_CH05,  "GRADO_CH05",  30, 6 },
        { GRADO_CHAPTER_CH05X, "GRADO_CH05X", 33, 7 },
        { GRADO_CHAPTER_CH06,  "GRADO_CH06",  36, 8 },
        { GRADO_CHAPTER_CH07,  "GRADO_CH07",  39, 9 },
        { GRADO_CHAPTER_CH08,  "GRADO_CH08",  42, 10 },
    };
    int foundCh05x = 0, foundCh06 = 0, foundCh07 = 0, foundCh08 = 0;
    int targetCount;
    int i;

    for (i = 0; i < (int)(sizeof(sM3Chapters) / sizeof(sM3Chapters[0])); i++)
    {
        const struct ROMChapterData * romCh = GetROMChapterStruct(sM3Chapters[i].ch);

        EXPECT(romCh != NULL);
        EXPECT(romCh->internalName != NULL);
        EXPECT(strcmp(romCh->internalName, sM3Chapters[i].expectName) == 0);
        EXPECT(romCh->mapEventDataId == sM3Chapters[i].expectEventId && romCh->mapEventDataId != 0);
        EXPECT(romCh->gmapEventId == sM3Chapters[i].expectGmapEventId);
        EXPECT(GradoHost_DebugToolsSelector_IsChapterAvailable(sM3Chapters[i].ch) == 1);
    }

    targetCount = DebugTools_GetLaunchTargetCount();
    EXPECT(targetCount >= 4);
    for (i = 0; i < targetCount; i++)
    {
        struct DebugToolsLaunchTarget target;
        EXPECT(DebugTools_GetLaunchTarget(i, &target) == 1);
        if (target.kind != DEBUGTOOLS_LAUNCH_TARGET_CHAPTER)
            continue;
        if (target.nodeId == NODE_SERAFEW && target.chapterId == GRADO_CHAPTER_CH05X)
            foundCh05x = 1;
        else if (target.nodeId == NODE_ADLAS_PLAINS && target.chapterId == GRADO_CHAPTER_CH06)
            foundCh06 = 1;
        else if (target.nodeId == NODE_RENVALL_07 && target.chapterId == GRADO_CHAPTER_CH07)
            foundCh07 = 1;
        else if (target.nodeId == NODE_RENVALL_08 && target.chapterId == GRADO_CHAPTER_CH08)
            foundCh08 = 1;
    }
    EXPECT(foundCh05x && foundCh06 && foundCh07 && foundCh08);

    /* Negative controls: out-of-range IDs, empty internalName (CHAPTER_48), and
     * unbacked event slots (CHAPTER_E_9) are rejected by real DebugToolsSelector_IsChapterAvailable(). */
    EXPECT(GradoHost_DebugToolsSelector_IsChapterAvailable(-1) == 0);
    EXPECT(GradoHost_DebugToolsSelector_IsChapterAvailable((int)gChapterDataCount) == 0);
    EXPECT(GetROMChapterStruct(CHAPTER_48)->internalName == NULL
        || GetROMChapterStruct(CHAPTER_48)->internalName[0] == '\0');
    EXPECT(GradoHost_DebugToolsSelector_IsChapterAvailable(CHAPTER_48) == 0);
    EXPECT(GradoHost_DebugToolsSelector_IsChapterAvailable(CHAPTER_49) == 0);
}

/* PR #543 Review 6403486787:
 *  - 4942645100 / 4971875820: CH-05 (3,2), CH-06 (5,2)/(13,10), and CH-08 (8,10) villages
 *    have both 1x2 pillage ruins and 1x1 visit-closure map changes (last-match lookup).
 *  - 4942645164: CH-06 closing scene guards GRADO_MSG_SCN_CH06_END_01 when Cormag is retired,
 *    showing retirement-appropriate narration without altering the committed Renais choice. */
static void RunTestReview6403486787Regressions(void)
{
    static const struct {
        u8 ch;
        s8 x;
        s8 y;
        int expectPillageId;
        int expectCloseId;
        s8 expectOrigX;
        s8 expectOrigY;
        u8 expectSizeX;
        u8 expectSizeY;
        int gateOffset;
        u16 expectRuinsGateTile;
        u16 expectClosedTile;
    } kM3Villages[4] = {
        { GRADO_CHAPTER_CH05, 3,  2,  3, 4, 3,  1, 1, 2, 1, 0x080Cu, 0x080Cu }, /* TC10 indoor stairwell 1x2 */
        { GRADO_CHAPTER_CH06, 5,  2,  0, 2, 4,  1, 3, 2, 4, 0x0C14u, 0x0080u }, /* TC2 town village 3x2 */
        { GRADO_CHAPTER_CH06, 16, 14, 1, 3, 15, 13, 3, 2, 4, 0x0C14u, 0x0080u }, /* TC2 town village 3x2 */
        { GRADO_CHAPTER_CH08, 10, 12, 0, 1, 9,  10, 3, 3, 7, 0x0FCCu, 0x0E50u }, /* TC6 desert village 3x3 */
    };
    int i;

    for (i = 0; i < 4; i++)
    {
        const struct MapChange * mc;
        int foundPillage = 0;
        int foundClose = 0;

        ResetTestWorld(kM3Villages[i].ch, 0, 1);
        EXPECT(GetMapChangeIdAt(kM3Villages[i].x, kM3Villages[i].y) == kM3Villages[i].expectCloseId);
        EXPECT(GetMapChangeIdAt(kM3Villages[i].x, (s8)(kM3Villages[i].y - 1)) == kM3Villages[i].expectPillageId);
        mc = (const struct MapChange *)GetChapterMapChangesPointer(kM3Villages[i].ch);
        EXPECT(mc != NULL);
        while (mc->id >= 0)
        {
            if (mc->id == kM3Villages[i].expectPillageId)
            {
                const u16 * tiles = (const u16 *)mc->data;
                EXPECT(mc->xOrigin == kM3Villages[i].expectOrigX && mc->yOrigin == kM3Villages[i].expectOrigY);
                EXPECT(mc->xSize == kM3Villages[i].expectSizeX && mc->ySize == kM3Villages[i].expectSizeY);
                EXPECT(tiles != NULL && tiles[kM3Villages[i].gateOffset] == kM3Villages[i].expectRuinsGateTile);
                foundPillage = 1;
            }
            else if (mc->id == kM3Villages[i].expectCloseId)
            {
                const u16 * tiles = (const u16 *)mc->data;
                EXPECT(mc->xOrigin == kM3Villages[i].x && mc->yOrigin == kM3Villages[i].y);
                EXPECT(mc->xSize == 1 && mc->ySize == 1);
                EXPECT(tiles != NULL && tiles[0] == kM3Villages[i].expectClosedTile);
                foundClose = 1;
            }
            ++mc;
        }
        EXPECT(foundPillage == 1 && foundClose == 1);
    }

    /* CH-08 5 authentic FE8 Desert Hidden Treasures + indoor TC3 stairwell VisitCommandUsability (#597). */
    {
        static const struct {
            u16 flag;
            s8 x1, y1, x2, y2;
            u16 expectItem;
        } kDesertTreasures[5] = {
            { EVFLAG_TMP(26), 2,  0,  4,  4,  ITEM_SWORD_KILLER },
            { EVFLAG_TMP(27), 8,  3,  10, 4,  ITEM_BOOSTER_SPD  },
            { EVFLAG_TMP(28), 18, 0,  20, 4,  ITEM_ANIMA_ELFIRE },
            { EVFLAG_TMP(29), 2,  7,  3,  9,  ITEM_BOOSTER_DEF  },
            { EVFLAG_TMP(30), 18, 13, 20, 15, ITEM_STAFF_PHYSIC },
        };
        const EventListScr * mev;
        int foundAreas = 0;

        ResetTestWorld(GRADO_CHAPTER_CH08, 0, 1);
        GradoCh08_InitOpeningState();
        mev = gGradoCh08Events.miscBasedEvents;
        EXPECT(mev != NULL);
        while ((mev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
        {
            if ((mev[0] & 0xFFFFu) == EVT_LIST_CMD_AREA)
            {
                u16 flg = (u16)((mev[0] >> 16) & 0xFFFFu);
                const EventScr * scr = (const EventScr *)(uintptr_t)mev[1];
                u32 xy = (u32)mev[2];
                s8 ax1 = (s8)(xy & 0xFFu);
                s8 ay1 = (s8)((xy >> 8) & 0xFFu);
                s8 ax2 = (s8)((xy >> 16) & 0xFFu);
                s8 ay2 = (s8)((xy >> 24) & 0xFFu);
                struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                struct Unit * krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
                int idx = foundAreas;

                EXPECT(idx < 5);
                EXPECT(flg == kDesertTreasures[idx].flag);
                EXPECT(ax1 == kDesertTreasures[idx].x1 && ay1 == kDesertTreasures[idx].y1);
                EXPECT(ax2 == kDesertTreasures[idx].x2 && ay2 == kDesertTreasures[idx].y2);
                EXPECT(amelia != NULL && krahl != NULL);

                /* 1. Negative control: Enemy stepping into desert zone clears flag & finds nothing */
                SetFlag(flg);
                gActiveUnit = krahl;
                sTestNextRn100 = 0;
                sExecGiveItemCount = 0;
                ExecuteTestEventScript(scr, NULL, 0);
                EXPECT(!CheckFlag(flg) && sExecGiveItemCount == 0 && gEventSlots[EVT_SLOT_C] == 0);

                /* 2. Negative control: Phantom summon clears flag & finds nothing */
                SetFlag(flg);
                amelia->pClassData = &sTestClassData[CLASS_PHANTOM];
                amelia->lck = 30;
                gActiveUnit = amelia;
                sTestNextRn100 = 0;
                ExecuteTestEventScript(scr, NULL, 0);
                EXPECT(!CheckFlag(flg) && sExecGiveItemCount == 0 && gEventSlots[EVT_SLOT_C] == 0);

                /* 2b. Negative control: Dead or 0-HP player unit (killed on counterattack inside AREA) never consumes buried item */
                SetFlag(flg);
                amelia->pClassData = &sTestClassData[CLASS_THIEF];
                amelia->state |= US_DEAD;
                amelia->curHP = 0;
                memset(amelia->items, 0, sizeof(amelia->items));
                gActiveUnit = amelia;
                sTestNextRn100 = 0;
                sExecGiveItemCount = 0;
                ExecuteTestEventScript(scr, NULL, 0);
                EXPECT(!CheckFlag(flg) && sExecGiveItemCount == 0 && amelia->items[0] == 0 && gEventSlots[EVT_SLOT_C] == 0);
                amelia->state &= ~US_DEAD;
                amelia->curHP = 20;

                /* 3. Negative control: Non-thief player unit with RN == GetUnitLuck (15 == 15) misses & keeps treasure retryable */
                amelia->pClassData = &sTestClassData[CLASS_RECRUIT];
                amelia->lck = 10;
                sTestUnitLuckBonus = 5;
                memset(amelia->items, 0, sizeof(amelia->items));
                SetFlag(flg);
                sTestNextRn100 = 15;
                ExecuteTestEventScript(scr, NULL, 0);
                EXPECT(!CheckFlag(flg) && sExecGiveItemCount == 0 && amelia->items[0] == 0);

                /* 4. Positive GetUnitLuck% roll: RN < Lck + bonus (14 < 10 + 5) finds exact buried item & keeps flag set */
                SetFlag(flg);
                sTestNextRn100 = 14;
                ExecuteTestEventScript(scr, NULL, 0);
                EXPECT(CheckFlag(flg) && sExecGiveItemCount == 1 && gEventSlots[EVT_SLOT_C] == 1);
                EXPECT(ITEM_INDEX(amelia->items[0]) == kDesertTreasures[idx].expectItem);
                sTestUnitLuckBonus = 0;

                /* 5. Positive Thief 100% guarantee: CLASS_THIEF & CLASS_ROGUE succeed even with Lck=0 and RN=99 */
                memset(amelia->items, 0, sizeof(amelia->items));
                amelia->pClassData = &sTestClassData[(idx % 2 == 0) ? CLASS_THIEF : CLASS_ROGUE];
                amelia->lck = 0;
                SetFlag(flg);
                sTestNextRn100 = 99;
                sExecGiveItemCount = 0;
                ExecuteTestEventScript(scr, NULL, 0);
                EXPECT(CheckFlag(flg) && sExecGiveItemCount == 1 && gEventSlots[EVT_SLOT_C] == 1);
                EXPECT(ITEM_INDEX(amelia->items[0]) == kDesertTreasures[idx].expectItem);

                amelia->pClassData = &sTestClassData[CLASS_RECRUIT];
                foundAreas++;
            }
            mev += 3;
        }
        sTestNextRn100 = 50;
        EXPECT(foundAreas == 5);

        /* Indoor TC3 VisitCommandUsability + real .mar + LOCA + MapChange coverage across all 4 landmarks:
         *   1) CH-05 (3,2) Steward stairwell (`TERRAIN_STAIRS` -> `0x0B44` `TERRAIN_FLOOR_REGULAR`)
         *   2) CH-05X (7,8) Study Archive stairwell (`TERRAIN_STAIRS` House -> `GRADO_FLAG_CH05X_LETTER_B`)
         *   3) CH-17 (10,2) Prayer Stele (`TERRAIN_PILLAR` -> `0x0D38` `TERRAIN_PILLAR` + `GRADO_FLAG_CH18X_OPEN`)
         *   4) CH-18 (16,10) Elwin Holding Cell stairwell (`TERRAIN_STAIRS` -> `0x0C44` `TERRAIN_FLOOR_REGULAR`
         *      when Elwin survived CH-14, and pre-closed `MENU_NOTSHOWN` when Elwin died in CH-14) */
        {
            extern void GradoCh17_InitOpeningState(void);
            extern void GradoCh18_InitOpeningState(void);
            static const struct {
                u8 ch;
                const char * marPath;
                int w, h;
                s8 x, y;
                u8 expectPreTerrain;
                int hasClosureChange;
                s8 expectCloseChangeId;
                s8 expectTopChangeId;
                u16 expectPostBaseTile;
                u8 expectPostTerrain;
                u16 expectStateSymbol;
            } kIndoorLandmarks[4] = {
                {
                    GRADO_CHAPTER_CH05, "graphics/map/layout/grado/CH05.mar", 17, 12,
                    3, 2, TERRAIN_STAIRS, 1, 4, 3, 0x080Cu, TERRAIN_FLOOR_REGULAR, GRADO_FLAG_CH05_STEWARD
                },
                {
                    GRADO_CHAPTER_CH05X, "graphics/map/layout/grado/CH05X.mar", 15, 11,
                    7, 8, TERRAIN_STAIRS, 0, -1, -1, 0u, TERRAIN_STAIRS, GRADO_FLAG_CH05X_LETTER_B
                },
                {
                    GRADO_CHAPTER_CH17, "graphics/map/layout/grado/CH17.mar", 26, 18,
                    13, 2, TERRAIN_PILLAR, 1, 1, 0, 0x012Cu, TERRAIN_FLOOR_MAGIC, GRADO_FLAG_CH18X_OPEN
                },
                {
                    GRADO_CHAPTER_CH18, "graphics/map/layout/grado/CH18.mar", 26, 18,
                    22, 14, TERRAIN_STAIRS, 1, 1, 0, 0x080Cu, TERRAIN_FLOOR_REGULAR, GRADO_FLAG_CH18_ELWIN_FREED
                },
            };
            int li;

            for (li = 0; li < 4; li++)
            {
                const struct ChapterEventGroup * lgrp;
                const EventListScr * lev;
                struct Unit * am;
                u16 lval = 0;
                int foundVisitLoca = 0;

                ResetTestWorld(kIndoorLandmarks[li].ch, 0, 1);
                if (kIndoorLandmarks[li].ch == GRADO_CHAPTER_CH18)
                    GradoState_WriteSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH14, 1);

                LoadRealTc3MarIntoTestWorld(
                    kIndoorLandmarks[li].marPath, kIndoorLandmarks[li].w, kIndoorLandmarks[li].h);
                if (kIndoorLandmarks[li].ch == GRADO_CHAPTER_CH05)
                    GradoCh05_InitOpeningState();
                else if (kIndoorLandmarks[li].ch == GRADO_CHAPTER_CH05X)
                    GradoCh05x_InitOpeningState();
                else if (kIndoorLandmarks[li].ch == GRADO_CHAPTER_CH17)
                    GradoCh17_InitOpeningState();
                else
                    GradoCh18_InitOpeningState();

                /* Decoded .mar terrain matches expected TC3 stairwell/pillar without manual override! */
                EXPECT(sTestBmMapTerrainRows[kIndoorLandmarks[li].y][kIndoorLandmarks[li].x]
                       == kIndoorLandmarks[li].expectPreTerrain);

                am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                EXPECT(am != NULL);
                am->xPos = kIndoorLandmarks[li].x;
                am->yPos = kIndoorLandmarks[li].y;
                am->state &= ~US_HAS_MOVED;
                gActiveUnit = am;
                EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);

                lgrp = GetChapterEventDataPointer(kIndoorLandmarks[li].ch);
                EXPECT(lgrp != NULL && lgrp->locationBasedEvents != NULL);
                lev = lgrp->locationBasedEvents;
                while ((lev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
                {
                    if ((lev[0] & 0xFFFFu) == EVT_LIST_CMD_VILL
                        || (lev[0] & 0xFFFFu) == EVT_LIST_CMD_LOCA)
                    {
                        u16 lflg = (u16)((lev[0] >> 16) & 0xFFFFu);
                        const EventScr * lscr = (const EventScr *)(uintptr_t)lev[1];
                        s8 lx = (s8)(lev[2] & 0xFFu);
                        s8 ly = (s8)((lev[2] >> 8) & 0xFFu);
                        u8 lcmd = (u8)((lev[2] >> 16) & 0xFFu);
                        if (lx == kIndoorLandmarks[li].x && ly == kIndoorLandmarks[li].y
                            && lcmd == TILE_COMMAND_VISIT)
                        {
                            SetFlag(lflg);
                            ExecuteTestEventScript(lscr, NULL, 0);
                            if (kIndoorLandmarks[li].hasClosureChange)
                            {
                                int cid = GetMapChangeIdAt(lx, ly);
                                EXPECT(cid == kIndoorLandmarks[li].expectCloseChangeId);
                                EXPECT(GetMapChangeIdAt(lx, (s8)(ly - 1))
                                       == kIndoorLandmarks[li].expectTopChangeId);
                                CallTileChangeEvent((u16)cid);
                                EXPECT(sTestBmMapBaseTileRows[ly][lx]
                                       == kIndoorLandmarks[li].expectPostBaseTile);
                            }
                            foundVisitLoca = 1;
                            break;
                        }
                    }
                    lev += 3;
                }
                EXPECT(foundVisitLoca == 1);
                EXPECT(sTestBmMapTerrainRows[kIndoorLandmarks[li].y][kIndoorLandmarks[li].x]
                       == kIndoorLandmarks[li].expectPostTerrain);
                EXPECT(GradoState_ReadSymbol(
                           kIndoorLandmarks[li].expectStateSymbol, kIndoorLandmarks[li].ch, &lval)
                       == GRADO_STATE_VALUE_VALID && lval == 1);
                EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
            }

            /* CH-18 negative control: when Elwin was NOT saved in CH-14, opening init pre-closes
             * EVFLAG_TMP(20) so VisitCommandUsability at (16,10) is immediately MENU_NOTSHOWN! */
            ResetTestWorld(GRADO_CHAPTER_CH18, 0, 1);
            LoadRealTc3MarIntoTestWorld("graphics/map/layout/grado/CH18.mar", 26, 18);
            GradoCh18_InitOpeningState();
            {
                struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                EXPECT(am != NULL);
                am->xPos = 22;
                am->yPos = 14;
                am->state &= ~US_HAS_MOVED;
                gActiveUnit = am;
                EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
            }
        }
    }

    /* CH-06 closing scene with Cormag retired vs active (4942645164). */
    {
        u16 msgs[24];
        u16 val = 0;
        int n;

        /* Retired Cormag: skips GRADO_MSG_SCN_CH06_END_01, plays highland narration, preserves Renais choice! */
        ResetTestWorld(GRADO_CHAPTER_CH06, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH06, 1);
        GradoCh06_InitOpeningState();
        ResetMenuQueue();
        PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, 2); /* DECLINE */
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
        sLastNextChapter = -1;
        n = ExecuteTestEventScript(gGradoCh06Events.endingSceneEvents, msgs, 24);
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_END_01));
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_NARRATION));
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_CHOICE_RENAIS_DECLINE));
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val)
               == GRADO_STATE_VALUE_VALID && val == GRADO_RENAIS_DECLINE);
        EXPECT(sLastNextChapter == GRADO_CHAPTER_CH07);

        /* Active Cormag: still plays GRADO_MSG_SCN_CH06_END_01 and preserves Renais choice! */
        ResetTestWorld(GRADO_CHAPTER_CH06, 0, 1);
        GradoCh06_InitOpeningState();
        {
            static const struct UnitDefinition kCormag = {
                .charIndex = GRADO_CHAR_CORMAG,
                .classIndex = CLASS_WYVERN_RIDER,
                .allegiance = FACTION_ID_BLUE,
                .level = 9,
                .xPosition = 3,
                .yPosition = 6,
            };
            LoadUnit(&kCormag);
        }
        ResetMenuQueue();
        PushMenuSelect(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, 0); /* FULL */
        PushMenuSelect(GRADO_MSG_CHOICE_CONFIRM_YES, 0);
        sLastNextChapter = -1;
        n = ExecuteTestEventScript(gGradoCh06Events.endingSceneEvents, msgs, 24);
        EXPECT(TestHasMsg(msgs, n, GRADO_MSG_SCN_CH06_END_01));
        EXPECT(!TestHasMsg(msgs, n, GRADO_MSG_SCN_CH07_OPEN_01_NARRATION));
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val)
               == GRADO_STATE_VALUE_VALID && val == GRADO_RENAIS_FULL);
        EXPECT(sLastNextChapter == GRADO_CHAPTER_CH07);
    }
}

int main(void)
{
    RunTestCh05AndGaidenGate();
    RunTestCh05xMain();
    RunTestCh06Main();
    RunTestCh07Main();
    RunTestCh08Main();
    RunTestReviewRegressions();
    RunTestM3WorldMapTransitions();
    RunTestDebugToolsChapterAvailability();
    RunTestReview6403486787Regressions();
    printf(
        "{\"status\":\"ok\","
        "\"tests\":[\"TEST-CH05-MAIN\",\"TEST-CH05X-LOCKED/UNLOCKED\","
        "\"TEST-CH05X-MAIN\",\"TEST-CH06-MAIN\",\"TEST-CH07-MAIN\",\"TEST-CH08-MAIN\"],"
        "\"worldmap_transitions_verified\":true,"
        "\"debugtools_m3_chapters_verified\":5}\n"
    );
    return 0;
}
