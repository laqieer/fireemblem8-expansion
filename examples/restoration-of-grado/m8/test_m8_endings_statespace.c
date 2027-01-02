#include "global.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "agb_sram.h"
#include "bm.h"
#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmenu.h"
#include "bmmind.h"
#include "bmreliance.h"
#include "bmsave.h"
#include "bmunit.h"
#include "chap_title.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "ending_details.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "expansion_config.h"
#include "fontgrp.h"
#include "hardware.h"
#include "proc.h"
#include "scene.h"
#include "uimenu.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_ending_rules.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

/* Real generated Grado support & character tables (26 playable owners, 44 pairs). */
#include "grado_m8_generated_tables.inc"
#include "grado_m8_host_classes.h"

/* Production symbols from providers/ending_details.c */
extern struct CharacterEndingEnt CONST_DATA gCharacterEndings_Eirika[];
extern struct CharacterEndingEnt CONST_DATA gCharacterEndings_Ephraim[];
extern struct CharacterEndingEnt * CONST_DATA gCharacterEndingsByRoute[];
extern struct EndingTitleEnt CONST_DATA gCharacterEndingTitleLut[];
extern struct EndingDefeatEnt CONST_DATA gCharacterEndingDefeatLut[];
extern struct Text * CONST_DATA gpCharacterEndingTexts;
extern int GetPidTitleTextId(int pid);
extern int GetPidDefeatType(int pid);
extern char * GetPidDefeatedEndingString(int pid);
extern void EndingBattleInitText(struct EndingBattleTextProc * proc);
extern bool DoesUnitHavePairedEnding(struct CharacterEndingEnt * pairingEnt, struct Unit * unit);
extern void LoadNextCharacterEnding(struct CharacterEndingProc * proc);

/* Real Huffman-encoded English message table from generated msg_data.c */
extern const u8 * const gMsgTable[];
extern const u32 gMsgHuffmanTable[];
extern const u32 * const gMsgHuffmanTableRoot;

/* Global engine RAM surfaces */
struct PlaySt gPlaySt;
struct Unit gUnitArrayBlue[62];
struct Unit gUnitArrayRed[50];
struct Unit gUnitArrayGreen[20];
struct Unit gUnitArrayPurple[5];
struct Unit * gActiveUnit = NULL;
u32 gEventSlots[EVENT_SLOT_COUNT];
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];
struct ActionData gActionData;
struct BmSt gBmSt;
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
CONST_DATA struct Unit * gUnitLookup[0x100] = { 0 };
CONST_DATA struct ClassData gClassData[0x100] = { { 0 } };
struct LCDControlBuffer gLCDControlBuffer;
u8 gGenericBuffer[0x2000];
u16 gBG0TilemapBuffer[32 * 32];
struct GMapData gGMData;
struct Struct030017A0 gDungeonState;
struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };
struct Font * gActiveFont = NULL;
struct Font gDefaultFont;
ChapTitle chap_title_data[0x50];
u16 gPaletteBuffer[0x200];
s8 sModifiedPalette;
struct ActiveEventRegistry gActiveEventRegistry;

static struct ClassData sTestClassData[0x100];
static struct UnitUsageStats sHostBwlStats[0x100];
static u8 sTestBmMapUnitRows[32][32];
static u8 * sTestBmMapUnitPtrs[32];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
struct Vec2 gBmMapSize = { 26, 20 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 31415;
static u32 sTestEventSlotCounter = 0u;
static char sHostMsgBuf[2048];
static int sLastProcGotoLabel = -1;

static int sMenuQueue[32];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;

static void FailTest(const char * msg, int line)
{
    fprintf(stderr, "M8 FAIL (line %d): %s\n", line, msg);
    exit(1);
}

#define EXPECT(cond) \
    do { \
        if (!(cond)) \
            FailTest(#cond, __LINE__); \
    } while (0)

static void QueueMenus(const int * actions, int n)
{
    int i;
    EXPECT(n >= 0 && n <= 32);
    sMenuQueueLen = n;
    sMenuQueuePos = 0;
    for (i = 0; i < n; i++)
        sMenuQueue[i] = actions[i];
}

/* Real FE8 Huffman decoder against generated msg_data.c */
static void DecodeMsgDataHuffmanInto(int index, char * outBuf, size_t outCap)
{
    const u8 * input;
    const u32 * current;
    u32 rootIndex;
    u32 nodeCount;
    u32 inputByteIndex = 0;
    u32 bitIndex = 8;
    u8 inputByte = 0;
    size_t outLen = 0;

    EXPECT(index >= 0);
    EXPECT(gMsgHuffmanTableRoot >= gMsgHuffmanTable);
    input = gMsgTable[index];
    EXPECT(input != NULL);

    rootIndex = (u32)(gMsgHuffmanTableRoot - gMsgHuffmanTable);
    nodeCount = rootIndex + 1u;

    for (;;)
    {
        u32 node;
        u32 steps = 0;
        u32 symbol;
        u8 low, high;

        current = gMsgHuffmanTableRoot;
        for (;;)
        {
            u32 bit, childIndex;
            EXPECT(steps++ < nodeCount);
            node = *current;
            EXPECT((node & 0x80000000u) == 0u);
            if (bitIndex == 8u)
            {
                inputByte = input[inputByteIndex++];
                bitIndex = 0u;
            }
            bit = (inputByte >> bitIndex) & 1u;
            bitIndex++;
            childIndex = bit ? ((node >> 16) & 0xFFFFu) : (node & 0xFFFFu);
            EXPECT(childIndex < nodeCount);
            current = &gMsgHuffmanTable[childIndex];
            node = *current;
            if ((node & 0x80000000u) != 0u)
                break;
        }

        symbol = node & 0xFFFFu;
        low = (u8)(symbol & 0xFFu);
        high = (u8)((symbol >> 8) & 0xFFu);

        EXPECT(outLen + 1 < outCap);
        outBuf[outLen++] = (char)low;
        if (low == 0)
            return;
        if (high != 0)
        {
            EXPECT(outLen + 1 < outCap);
            outBuf[outLen++] = (char)high;
        }
    }
}

char * GetStringFromIndex(int index)
{
    DecodeMsgDataHuffmanInto(index, sHostMsgBuf, sizeof(sHostMsgBuf));
    return sHostMsgBuf;
}

const struct CharacterData * GetCharacterData(int id)
{
    return (id > 0 && id < 0x100) ? &gCharacterData[id - 1] : NULL;
}

const struct ClassData * GetClassData(int id)
{
    return (id > 0 && id < 0x100) ? &sTestClassData[id] : NULL;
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

struct Unit * GetUnitFromCharIdAndFaction(int charId, int faction)
{
    int i;
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && u->pCharacterData->number == charId)
            return u;
    }
    return NULL;
}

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
        unit->pClassData = &sTestClassData[0];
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
    const struct CharacterData * cd;
    if (d == NULL || d->charIndex == 0)
        return NULL;
    cd = GetCharacterData(d->charIndex);
    EXPECT(cd != NULL);
    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
    u = (faction == FACTION_BLUE) ? GetUnitFromCharId(d->charIndex) : NULL;
    if (u == NULL) u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);
    u->pCharacterData = cd;
    u->pClassData = &sTestClassData[d->classIndex];
    u->level = d->level;
    u->maxHP = 28; u->curHP = 28; u->pow = 10;
    u->xPos = d->xPosition; u->yPos = d->yPosition;
    u->ai1 = d->ai[0]; u->ai2 = d->ai[1];
    for (k = 0; k < 8; k++)
    {
        u->ranks[k] = u->pClassData->baseRanks[k];
        if (u->pCharacterData->baseRanks[k] != 0)
            u->ranks[k] = u->pCharacterData->baseRanks[k];
    }
    for (k = 0; k < 4; k++) u->items[k] = d->items[k];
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
    if (unit != NULL && levelCount != 0) unit->pow = (s8)(unit->pow + levelCount);
}

bool UnitAddItem(struct Unit * unit, int item)
{
    int i;
    if (unit == NULL) return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if (unit->items[i] == 0) { unit->items[i] = (u16)item; return TRUE; }
    return FALSE;
}

int MakeNewItem(int item) { return item & 0xFF; }
int GetUnitMaxHp(struct Unit * u) { return (u != NULL && u->maxHP > 0) ? u->maxHP : 20; }
void SetUnitHp(struct Unit * u, int v) { if (u != NULL) u->curHP = (s8)v; }
int GetUnitItemSlot(struct Unit * u, int itemIndex)
{
    int i;
    if (u == NULL) return -1;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if ((u->items[i] & 0xFF) == itemIndex) return i;
    return -1;
}
int GetItemIndex(int item) { return item & 0xFF; }
int GetConvoyItemSlot(int item) { (void)item; return -1; }
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
bool8 HasConvoyAccess(void) { return TRUE; }
struct Trap * GetTrap(int id) { return &sTestTraps[id & 63]; }
struct UnitUsageStats * GetPidStats(u8 pid) { return &sHostBwlStats[pid]; }
const char * GetWorldMapNodeName(u32 nodeId) { (void)nodeId; return GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_00); }
void Text_SetCursor(struct Text * text, int x) { (void)text; (void)x; }
void Text_SetColor(struct Text * text, int c) { (void)text; (void)c; }
void ClearText(struct Text * text) { (void)text; }
void PutText(struct Text * th, u16 * dst) { (void)th; (void)dst; }
void BG_EnableSyncByMask(int bg) { (void)bg; }
void Proc_Goto(ProcPtr proc, int label) { (void)proc; sLastProcGotoLabel = label; }
void CallMapSupportEvent(u16 m, u16 t) { (void)m; (void)t; }
void InitTargets(int x, int y) { (void)x; (void)y; }
void AddTarget(int x, int y, int u, int t) { (void)x; (void)y; (void)u; (void)t; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d; (void)n; return MENU_ENABLED; }

struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p)
{
    (void)p;
    if (d != NULL && sMenuQueuePos < sMenuQueueLen)
    {
        int act = sMenuQueue[sMenuQueuePos++];
        if (act < 0)
        {
            if (d->onBPress != NULL) d->onBPress(NULL, NULL);
        }
        else if (d->menuItems[act].onSelected != NULL)
        {
            d->menuItems[act].onSelected(NULL, NULL);
        }
    }
    return NULL;
}

void StartArmoryScreen(struct Unit * u, const u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void CallEvent(const u16 * ev, u8 t) { (void)ev; (void)t; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { (void)m; }
void CallBattleQuoteEventInBattle(u16 m) { (void)m; }
void EventEngine_CreateBattle(const u16 * ev) { (void)ev; }
u32 GetBattleMapKind(void) { return 0; }
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y) { (void)e; (void)a; (void)b; (void)y; }
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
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

void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
void CpuSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void CpuFastSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void Decompress(void const * s, void * d) { (void)s; (void)d; }
void InitText(struct Text * th, int w) { memset(th, 0, sizeof(*th)); th->tile_width = (u8)w; }
int GetStringTextCenteredPos(int x, const char * s) { (void)x; (void)s; return 8; }
void Text_InsertDrawString(struct Text * th, int x, int c, const char * s) { (void)th; (void)x; (void)c; (void)s; }
void InitTextFont(struct Font * f, void * d, int c, int t) { memset(f, 0, sizeof(*f)); f->vramDest = d; f->chr_counter = (u16)c; f->tileref = (u16)t; }
void SetTextFont(struct Font * f) { gActiveFont = f; }
int BattleEventEngineExists(void) { return 0; }
void CopyToPaletteBuffer(const void * s, int b, int sz) { (void)s; (void)b; (void)sz; }
void RefreshAllies(void) {}
int GetMapChangeIdAt(int x, int y) { (void)x; (void)y; return -1; }
void CallTileChangeEvent(u16 id) { (void)id; }
int NextRN_100(void) { return 50; }
int GetUnitLuck(struct Unit * unit) { return unit != NULL ? (int)unit->lck : 0; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void StartArmoryScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartSecretShopScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
CONST_DATA EventScr EventScr_GameOver[] = { 0 };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { 0 };
void CallGameOverEvent(void) {}
int AreAnyEnemyUnitDead(void)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD))
            return 1;
    }
    return 0;
}
u16 CountAvailableBlueUnits(void)
{
    int i;
    u16 c = 0;
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & (US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE)))
            c++;
    }
    return c;
}
int StringCompare(const char * a, const char * b) { return strcmp(a, b) == 0; }
u32 GetGameClock(void) { return (u32)sTestGameClock; }
void SetGameTime(int v) { sTestGameClock = v; }
void WritePidStats(void * d) { (void)d; }
void ReadPidStats(void * s) { (void)s; }
void WriteChapterStats(void * d) { (void)d; }
void ReadChapterStats(const void * s) { (void)s; }
void WriteWorldMapStuff(void * d, void * s) { (void)d; (void)s; }
void ReadWorldMapStuff(const void * s, void * d) { (void)s; (void)d; }
void StoreGMMonsterRnState(void * d) { (void)d; }
void LoadGMMonsterRnState(void * s) { (void)s; }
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

static void ResetTestWorld(u8 chapterIndex)
{
    int i, y;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(sTestClassData, 0, sizeof(sTestClassData));
    memset(sHostBwlStats, 0, sizeof(sHostBwlStats));
    memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
    gActiveUnit = NULL;
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;
    sLastProcGotoLabel = -1;

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], 1, sizeof(sTestBmMapTerrainRows[y]));
    }
    for (i = 0; i < 0x100; i++)
        sTestClassData[i].number = (u8)i;
    InitGradoHostClasses(sTestClassData);
    InitUnits();

    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterModeIndex = CHAPTER_MODE_COMMON;
    gPlaySt.config.controller = 1;
    gPlaySt.partyGoldAmount = 1000;
    ResetPermanentFlags();
}

static int CountFactionUnits(int faction)
{
    int s = faction + 1;
    int e = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, c = 0;
    for (i = s; i < e; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD))
            c++;
    }
    return c;
}

static int HasRedUnitAt(u8 charId, u8 classId, s8 x, s8 y)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD)
            && u->pCharacterData->number == charId
            && u->pClassData != NULL && u->pClassData->number == classId
            && u->xPos == x && u->yPos == y)
            return 1;
    }
    return 0;
}

/* Real EventScr bytecode interpreter (mirrors FE8 EV_CMD_ENDTEXT clobbering EVT_SLOT_C). */
struct ExecTrace
{
    u16 textShown[64];
    int textCount;
    int hitCredits;
};

static int CountTextShown(const struct ExecTrace * tr, u16 msgId)
{
    int i, c = 0;
    for (i = 0; i < tr->textCount; i++)
        if (tr->textShown[i] == msgId) c++;
    return c;
}

static const EventScr * FindLabel(const EventScr * base, u16 labelId)
{
    const EventScr * p = base;
    int guard = 0;
    while (guard++ < 2048)
    {
        u16 w0 = (u16)(p[0] & 0xFFFFu);
        u16 arg0 = (u16)((p[0] >> 16) & 0xFFFFu);
        u8 op = (u8)(w0 >> 8);
        u8 sz = (u8)((w0 >> 4) & 0xF);
        u8 sub = (u8)(w0 & 0xF);
        int words = (sz >= 2) ? (sz / 2) : 1;
        if (sz == 0) break;
        if (op == EV_CMD_LABEL && arg0 == labelId) return p + words;
        if (op == EV_CMD_END && sub == EVSUBCMD_ENDA) break;
        p += words;
    }
    return NULL;
}

static void RunEventScr(const EventScr * scr, struct ExecTrace * tr)
{
    const EventScr * base = scr;
    const EventScr * p = base;
    int steps = 0;
    while (steps++ < 2048)
    {
        u16 w0 = (u16)(p[0] & 0xFFFFu);
        u16 arg0 = (u16)((p[0] >> 16) & 0xFFFFu);
        u8 op = (u8)(w0 >> 8);
        u8 sz = (u8)((w0 >> 4) & 0xF);
        u8 sub = (u8)(w0 & 0xF);
        int words = (sz >= 2) ? (sz / 2) : 1;
        EXPECT(sz != 0);
        if (op == EV_CMD_END && sub == EVSUBCMD_ENDA) break;
        else if (op == EV_CMD_LABEL || op == EV_CMD_EVBITMODIFY
                 || (op == EV_CMD_EVSET && (sub == EVSUBCMD_EVBIT_T || sub == EVSUBCMD_EVBIT_F))
                 || op == EV_CMD_BGMCHANGE_12 || op == EV_CMD_FADE || op == EV_CMD_SETTEXTTYPE
                 || op == EV_CMD_SHOWBG || op == EV_CMD_CLEARSCREEN)
        {
            p += words;
        }
        else if (op == EV_CMD_SVAL)
        {
            if (arg0 < EVENT_SLOT_COUNT) gEventSlots[arg0] = (u32)p[1];
            p += words;
        }
        else if (op == EV_CMD_CALL)
        {
            const EventScr * target = (const EventScr *)(uintptr_t)p[1];
            EXPECT(target != NULL);
            RunEventScr(target, tr);
            p += words;
        }
        else if (op == EV_CMD_GOTO)
        {
            const EventScr * dst = FindLabel(base, arg0);
            EXPECT(dst != NULL);
            p = dst;
        }
        else if (op == EV_CMD_BRANCH && (sub == EVSUBCMD_BEQ || sub == EVSUBCMD_BNE))
        {
            u16 sA = (u16)(p[1] & 0xFFFFu);
            u16 sB = (u16)((p[1] >> 16) & 0xFFFFu);
            u32 vA = (sA < EVENT_SLOT_COUNT) ? gEventSlots[sA] : 0;
            u32 vB = (sB < EVENT_SLOT_COUNT) ? gEventSlots[sB] : 0;
            int take = (sub == EVSUBCMD_BEQ) ? (vA == vB) : (vA != vB);
            if (take) { const EventScr * dst = FindLabel(base, arg0); EXPECT(dst != NULL); p = dst; }
            else p += words;
        }
        else if (op == EV_CMD_ASMC)
        {
            void (*fn)(ProcPtr) = (void (*)(ProcPtr))(uintptr_t)p[1];
            EXPECT(fn != NULL);
            fn(NULL);
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            EXPECT(tr->textCount < 64);
            tr->textShown[tr->textCount++] = arg0;
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_REMA)
        {
            p += words;
        }
        else if (op == EV_CMD_ENDTEXT)
        {
            gEventSlots[EVT_SLOT_C] = 0;
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC4)
        {
            tr->hitCredits = 1;
            p += words;
        }
        else
        {
            fprintf(stderr, "Unsupported EventScr opcode 0x%02X sub 0x%X\n", op, sub);
            FailTest("unsupported EventScr opcode", __LINE__);
        }
    }
    EXPECT(steps < 2048);
}

/* =========================================================================
 * 1. TEST-END-ALL: Exhaustive 3^9 x 4 = 78,732 national ending verification
 * ========================================================================= */
static const enum GradoStateSymbol kNineChoiceSyms[9] = {
    GRADO_STATE_LEGITIMACY,
    GRADO_STATE_RENAIS,
    GRADO_STATE_SALTROAD,
    GRADO_STATE_TRUTH,
    GRADO_STATE_RATION,
    GRADO_STATE_WYVERN,
    GRADO_STATE_VILLAGE,
    GRADO_STATE_RAUSTEN_MED,
    GRADO_STATE_RAUSTEN_DATA,
};

static const enum GradoStateSymbol kTransitionSyms[3] = {
    GRADO_FLAG_CH18_TRANSITION_SMOOTH,
    GRADO_FLAG_CH18_TRANSITION_MIXED,
    GRADO_FLAG_CH18_TRANSITION_CONFLICT,
};

static int RunTestEndAll78732(void)
{
    int priorIdx;
    int dir;
    int total = 0;

    EXPECT(GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID);

    /* Negative controls: invalid direction 0 / 5 rejected, unset -> REOPEN, multi-hot -> CONFLICT */
    ResetTestWorld(GRADO_CHAPTER_CHFINAL);
    {
        u16 out = 0xBEEF;
        EXPECT(GradoState_ResolveEnding(GRADO_CHAPTER_CHFINAL, &out) == GRADO_STATE_LOAD_REOPEN);
        GradoCh18_ApplyDirectionChoice(0);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &out) == GRADO_STATE_VALUE_UNSET);
        GradoCh18_ApplyDirectionChoice(5);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &out) == GRADO_STATE_VALUE_UNSET);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, 5) == GRADO_STATE_VALUE_RANGE);
        GradoChFinal_RecordSealAndEnding();
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &out) == GRADO_STATE_VALUE_UNSET);

        /* Multi-hot corrupt direction fails closed with GRADO_STATE_LOAD_CONFLICT */
        SetFlag(166);
        SetFlag(167);
        EXPECT(GradoState_ResolveEnding(GRADO_CHAPTER_CHFINAL, &out) == GRADO_STATE_LOAD_CONFLICT);
    }

    /* Exhaustive enumeration over all 3^9 = 19,683 prior-choice tuples x 4 directions = 78,732 */
    for (priorIdx = 0; priorIdx < 19683; priorIdx++)
    {
        int tmp = priorIdx;
        int k;
        u16 vals[9];

        for (k = 0; k < 9; k++)
        {
            vals[k] = (u16)((tmp % 3) + 1);
            tmp /= 3;
        }

        for (dir = GRADO_DIR_CENTRAL; dir <= GRADO_DIR_RECKONING; dir++)
        {
            u16 resolved = 0, symEnd = 0, readDir = 0;
            enum GradoStateSymbol tone = kTransitionSyms[(priorIdx + dir) % 3];

            ResetPermanentFlags();
            ResetChapterFlags();
            for (k = 0; k < 9; k++)
                EXPECT(GradoState_WriteSymbol(kNineChoiceSyms[k], GRADO_CHAPTER_CHFINAL, vals[k]) == GRADO_STATE_VALUE_VALID);

            EXPECT(GradoState_RecordTransition(tone, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
            GradoCh18_ApplyDirectionChoice((u16)dir);
            EXPECT(gEventSlots[EVT_SLOT_C] == (u32)dir);

            GradoChFinal_RecordSealAndEnding();
            EXPECT(gEventSlots[EVT_SLOT_C] == (u32)dir);
            EXPECT(GradoState_ResolveEnding(GRADO_CHAPTER_CHFINAL, &resolved) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &symEnd) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &readDir) == GRADO_STATE_VALUE_VALID);
            EXPECT(resolved == (u16)dir && symEnd == (u16)dir && readDir == (u16)dir);
            EXPECT(resolved >= GRADO_DIR_CENTRAL && resolved <= GRADO_DIR_RECKONING);
            total++;
        }
    }

    EXPECT(total == 78732);
    return total;
}

/* =========================================================================
 * 2. TEST-STATE-REACHABILITY:
 *    - 4 boundary priors x 4 dirs x 16 retreats x 3 Roderich x 3 Lund x 2 CH18X = 4,608 vectors
 *    - Missing-direction reopening (lifecycle.c + EventScr bytecode for all 4 dirs)
 *    - EXILED missing recovery + ZERO Silver Lance replay / inventory confiscation
 *    - Lund missing recovery (ABANDONED) + corrupt/incompatible fail-closed controls
 * ========================================================================= */
static int RunTestStateReachabilityAndRecovery(void)
{
    static const u16 kBoundaryPriors[4][9] = {
        { 1, 1, 1, 1, 1, 1, 1, 1, 1 },
        { 2, 2, 2, 2, 2, 2, 2, 2, 2 },
        { 3, 3, 3, 3, 3, 3, 3, 3, 3 },
        { 1, 2, 3, 1, 2, 3, 1, 2, 3 },
    };
    static const enum GradoStateSymbol kClearFlags[9] = {
        GRADO_FLAG_CH02_CLEAR, GRADO_FLAG_CH06_CLEAR, GRADO_FLAG_CH08_CLEAR,
        GRADO_FLAG_CH10_CLEAR, GRADO_FLAG_CH11_CLEAR, GRADO_FLAG_CH13_CLEAR,
        GRADO_FLAG_CH14_CLEAR, GRADO_FLAG_CH15_CLEAR, GRADO_FLAG_CH18_CLEAR,
    };
    static const enum GradoStateSymbol kRetreatSyms[4] = {
        GRADO_STATE_RETREAT_DUESSEL,
        GRADO_STATE_RETREAT_KNOLL,
        GRADO_STATE_RETREAT_CORMAG,
        GRADO_STATE_RETREAT_NATASHA,
    };
    static const u16 kOpenMsgs[4] = {
        GRADO_MSG_SCN_ENDING_CENTRAL_OPEN,
        GRADO_MSG_SCN_ENDING_AUTONOMY_OPEN,
        GRADO_MSG_SCN_ENDING_FOREIGN_OPEN,
        GRADO_MSG_SCN_ENDING_RECKONING_OPEN,
    };
    static const u16 kCloseMsgs[4] = {
        GRADO_MSG_SCN_ENDING_CENTRAL_CLOSE,
        GRADO_MSG_SCN_ENDING_AUTONOMY_CLOSE,
        GRADO_MSG_SCN_ENDING_FOREIGN_CLOSE,
        GRADO_MSG_SCN_ENDING_RECKONING_CLOSE,
    };

    struct ExpansionSaveMeta meta;
    int pIdx, dir, rMask, rod, lund, open18x;
    int vectors = 0;

    BuildCurrentExpansionSaveMeta(&meta);

    /* A. 4,608 reachability vectors through real GradoState_PreflightSave + ending resolution */
    for (pIdx = 0; pIdx < 4; pIdx++)
    {
        for (dir = GRADO_DIR_CENTRAL; dir <= GRADO_DIR_RECKONING; dir++)
        {
            for (rMask = 0; rMask < 16; rMask++)
            {
                for (rod = GRADO_RODERICH_KILLED; rod <= GRADO_RODERICH_EXILED; rod++)
                {
                    for (lund = GRADO_LUND_CAPTURED; lund <= GRADO_LUND_ABANDONED; lund++)
                    {
                        for (open18x = 0; open18x <= 1; open18x++)
                        {
                            struct GradoStateFlagView view;
                            struct GradoStateLoadDiagnostic diag;
                            u16 ending = 0;
                            int k;

                            ResetPermanentFlags();
                            ResetChapterFlags();
                            for (k = 0; k < 9; k++)
                            {
                                EXPECT(GradoState_WriteSymbol(kNineChoiceSyms[k], GRADO_CHAPTER_CHFINAL, kBoundaryPriors[pIdx][k]) == GRADO_STATE_VALUE_VALID);
                                EXPECT(GradoState_WriteSymbol(kClearFlags[k], GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
                            }
                            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
                            EXPECT(GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, (u16)rod) == GRADO_STATE_VALUE_VALID);
                            EXPECT(GradoState_RecordResolution(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
                            EXPECT(GradoState_WriteSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, (u16)lund) == GRADO_STATE_VALUE_VALID);
                            EXPECT(GradoState_RecordResolution(GRADO_STATE_LUND, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
                            if (open18x)
                                EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH17, 1) == GRADO_STATE_VALUE_VALID);
                            for (k = 0; k < 4; k++)
                                if (rMask & (1 << k))
                                    EXPECT(GradoState_WriteSymbol(kRetreatSyms[k], GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);

                            view.chapterFlags = NULL;
                            view.chapterBytes = 0;
                            view.permanentFlags = GetPermanentFlagBits();
                            view.permanentBytes = GetPermanentFlagBitsSize();
                            EXPECT(GradoState_PreflightSave(
                                SAVE_COMPAT_CURRENT, &meta, GRADO_LOAD_NORMAL, GRADO_CHAPTER_CHFINAL, &view, &diag
                            ) == GRADO_STATE_LOAD_VALID);

                            GradoChFinal_RecordSealAndEnding();
                            EXPECT(GradoState_ResolveEnding(GRADO_CHAPTER_CHFINAL, &ending) == GRADO_STATE_LOAD_VALID);
                            EXPECT(ending == (u16)dir);
                            vectors++;
                        }
                    }
                }
            }
        }
    }
    EXPECT(vectors == 4608);

    /* B. Missing-direction reopening (lifecycle.c + real EventScr_GradoChFinal_Ending for ALL 4 directions!) */
    for (dir = GRADO_DIR_CENTRAL; dir <= GRADO_DIR_RECKONING; dir++)
    {
        struct GradoStateLoadDiagnostic diag;
        struct ExecTrace tr;
        int actions[4];
        int other;
        u16 val = 0;

        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        ResetTestSram();
        EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_VALID);
        WriteGameSave(SAVE_ID_GAME0);

        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_REOPEN);
        EXPECT(diag.recovery == GRADO_STATE_RECOVERY_REOPEN_DIRECTION);
        EXPECT(diag.missingSymbol == GRADO_STATE_DIRECTION);

        /* Direct call refuses to guess AUTONOMY */
        GradoChFinal_RecordSealAndEnding();
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_UNSET);

        /* Real EventScr bytecode reopens EventScr_GradoCh18_FourWayPrompt: B-cancel first, then pick dir & confirm! */
        GradoChFinal_InitOpeningState();
        GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM)->state |= US_DEAD;
        actions[0] = (dir == GRADO_DIR_CENTRAL) ? 1 : 0; /* pick wrong dir */
        actions[1] = -1;                                  /* B-cancel confirmation! */
        actions[2] = dir - 1;                             /* pick exact target dir */
        actions[3] = 0;                                   /* confirm Yes */
        QueueMenus(actions, 4);
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
        EXPECT(tr.hitCredits == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == (u16)dir);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == (u16)dir);
        for (other = 0; other < 4; other++)
        {
            EXPECT(CountTextShown(&tr, kOpenMsgs[other]) == (other == (dir - 1) ? 1 : 0));
            EXPECT(CountTextShown(&tr, kCloseMsgs[other]) == (other == (dir - 1) ? 1 : 0));
        }
    }

    /* C. EXILED missing recovery & NO Silver Lance replay / NO confiscation! */
    {
        struct GradoStateLoadDiagnostic diag;
        u16 rodVal = 0;
        int variant;

        /* C1: Pre-resolve unset MUST NOT prematurely mark EXILED */
        ResetTestWorld(GRADO_CHAPTER_CH18);
        ResetTestSram();
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, &rodVal) == GRADO_STATE_VALUE_UNSET);

        /* C2: Post-resolve unset recovers strictly to EXILED with ZERO inventory/gold mutation!
         *     variant 0: Amelia has Iron Lance only (NO Silver Lance -> must NOT replay Silver Lance!)
         *     variant 1: Amelia already holds Silver Lance + Elixir (-> must NOT confiscate Silver Lance!) */
        for (variant = 0; variant < 2; variant++)
        {
            static const struct UnitDefinition sAmeliaIron[] = {
                { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE,
                  .level = 20, .xPosition = 9, .yPosition = 12, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
                { 0 },
            };
            static const struct UnitDefinition sAmeliaSilver[] = {
                { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE,
                  .level = 20, .xPosition = 9, .yPosition = 12, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
                { 0 },
            };
            u16 itemsBefore[UNIT_ITEM_COUNT];
            u16 convoyBefore[200];
            u32 goldBefore;
            struct Unit * amelia;
            int foundRod = 0;
            unsigned int ri;

            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            ResetTestSram();
            LoadUnits(variant == 0 ? sAmeliaIron : sAmeliaSilver);
            gPlaySt.partyGoldAmount = (variant == 0) ? 4321u : 7777u;
            sTestConvoyItems[0] = ITEM_SWORD_IRON;
            sTestConvoyItems[1] = (variant == 1) ? ITEM_LANCE_SILVER : ITEM_AXE_IRON;
            /* Record valid CH-18 direction + resolution, then clear Roderich one-hot bits (flags 170..172) */
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, GRADO_RODERICH_KILLED) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_RecordResolution(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
            ClearFlag(170); ClearFlag(171); ClearFlag(172);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, &rodVal) == GRADO_STATE_VALUE_UNSET);

            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            EXPECT(amelia != NULL);
            memcpy(itemsBefore, amelia->items, sizeof(itemsBefore));
            memcpy(convoyBefore, sTestConvoyItems, sizeof(convoyBefore));
            goldBefore = gPlaySt.partyGoldAmount;

            WriteGameSave(SAVE_ID_GAME0);
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));

            EXPECT(GradoState_PreflightNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_RECOVERY);
            EXPECT(diag.recovery == GRADO_STATE_RECOVERY_RODERICH_EXILED);
            EXPECT(diag.missingSymbol == GRADO_STATE_RODERICH);

            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            for (ri = 0; ri < diag.recoveredCount; ri++)
                if (diag.recoveredSymbols[ri] == GRADO_STATE_RODERICH)
                    foundRod = 1;
            EXPECT(foundRod == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, &rodVal) == GRADO_STATE_VALUE_VALID);
            EXPECT(rodVal == GRADO_RODERICH_EXILED);

            /* Prove ZERO resource replay or confiscation! */
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            EXPECT(amelia != NULL);
            EXPECT(gPlaySt.partyGoldAmount == goldBefore);
            EXPECT(memcmp(amelia->items, itemsBefore, sizeof(itemsBefore)) == 0);
            EXPECT(memcmp(sTestConvoyItems, convoyBefore, sizeof(convoyBefore)) == 0);
            if (variant == 0)
                EXPECT(GetUnitItemSlot(amelia, ITEM_LANCE_SILVER) == -1);
            else
                EXPECT(GetUnitItemSlot(amelia, ITEM_LANCE_SILVER) == 0);
        }

        /* C3: Valid KILLED / CAPTURED / EXILED is NEVER overwritten on load */
        for (rod = GRADO_RODERICH_KILLED; rod <= GRADO_RODERICH_EXILED; rod++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            ResetTestSram();
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_AUTONOMY) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, (u16)rod) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_RecordResolution(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
            WriteGameSave(SAVE_ID_GAME0);
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(diag.recoveredCount == 0);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, &rodVal) == GRADO_STATE_VALUE_VALID && rodVal == (u16)rod);
        }

        /* C4: Corrupt multi-bit Roderich fails closed (CONFLICT), unsupported epoch fails closed (INCOMPATIBLE) */
        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        ResetTestSram();
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_FOREIGN) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_VALID);
        SetFlag(124); /* GRADO_INTERNAL_RODERICH_RESOLVED */
        SetFlag(170); SetFlag(171); /* corrupt multi-hot KILLED + CAPTURED */
        WriteGameSave(SAVE_ID_GAME0);
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_CONFLICT);

        /* Unsupported epoch = 2 fails closed with GRADO_STATE_LOAD_INCOMPATIBLE */
        {
            struct ExpansionSaveMeta badMeta;
            BuildCurrentExpansionSaveMeta(&badMeta);
            badMeta.compatEpoch = 2;
            WriteAndVerifySramFast(&badMeta, &gSram->expansionSaveMeta, sizeof(badMeta));
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_INCOMPATIBLE);
        }
    }

    /* D. Lund missing recovery -> ABANDONED without touching valid states or inventory */
    {
        struct GradoStateLoadDiagnostic diag;
        u16 lundVal = 0;

        /* Pre-resolve unset stays unset */
        ResetTestWorld(GRADO_CHAPTER_CH16);
        ResetTestSram();
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH16, &lundVal) == GRADO_STATE_VALUE_UNSET);

        /* Post-resolve unset recovers strictly to GRADO_LUND_ABANDONED (3) with unchanged gold */
        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        ResetTestSram();
        gPlaySt.partyGoldAmount = 5555u;
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_RECKONING) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, GRADO_LUND_CAPTURED) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_RecordResolution(GRADO_STATE_LUND, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
        ClearFlag(173); ClearFlag(174); ClearFlag(175);
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));

        EXPECT(GradoState_PreflightNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_RECOVERY);
        EXPECT(diag.recovery == GRADO_STATE_RECOVERY_LUND_ABANDONED);
        EXPECT(diag.missingSymbol == GRADO_STATE_LUND);
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CHFINAL, &lundVal) == GRADO_STATE_VALUE_VALID && lundVal == GRADO_LUND_ABANDONED);
        EXPECT(gPlaySt.partyGoldAmount == 5555u);

        /* Valid EXPOSED / RESCUED / ABANDONED preserved */
        for (lund = GRADO_LUND_CAPTURED; lund <= GRADO_LUND_ABANDONED; lund++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            ResetTestSram();
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_RECKONING) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, (u16)lund) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_RecordResolution(GRADO_STATE_LUND, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
            WriteGameSave(SAVE_ID_GAME0);
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(diag.recoveredCount == 0);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CHFINAL, &lundVal) == GRADO_STATE_VALUE_VALID && lundVal == (u16)lund);
        }

        /* Corrupt multi-bit Lund fails closed (CONFLICT) */
        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        ResetTestSram();
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL) == GRADO_STATE_VALUE_VALID);
        SetFlag(126); SetFlag(173); SetFlag(175);
        WriteGameSave(SAVE_ID_GAME0);
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_CONFLICT);
    }

    return vectors;
}

/* =========================================================================
 * 3. TEST-STATE-OVERLAY / TEST-END-OVERLAY:
 *    Independently verify ALL 14 overlay domains in real EventScr bytecode
 *    across ALL 4 directions without EVER altering national ending identity!
 * ========================================================================= */
struct DirEndingMsgs
{
    u16 open, talk, intro, close;
    u16 transition[3];
    u16 choices[9][3]; /* order matching kNineChoiceSyms */
    u16 roderich[3];
    u16 retDuessel, retNatasha;
};

#define INIT_DIR_MSGS(DIR) { \
    GRADO_MSG_SCN_ENDING_##DIR##_OPEN, \
    GRADO_MSG_SCN_ENDING_##DIR##_TALK, \
    GRADO_MSG_SCN_ENDING_##DIR##_INTRO, \
    GRADO_MSG_SCN_ENDING_##DIR##_CLOSE, \
    { GRADO_MSG_SCN_ENDING_##DIR##_TRANSITION_SMOOTH, \
      GRADO_MSG_SCN_ENDING_##DIR##_TRANSITION_MIXED, \
      GRADO_MSG_SCN_ENDING_##DIR##_TRANSITION_CONFLICT }, \
    { \
      { GRADO_MSG_SCN_ENDING_##DIR##_LEGITIMACY_CENTRAL, GRADO_MSG_SCN_ENDING_##DIR##_LEGITIMACY_COUNCIL, GRADO_MSG_SCN_ENDING_##DIR##_LEGITIMACY_LOCAL }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_RENAIS_FULL, GRADO_MSG_SCN_ENDING_##DIR##_RENAIS_LIMITED, GRADO_MSG_SCN_ENDING_##DIR##_RENAIS_DECLINE }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_SALTROAD_SUPPRESS, GRADO_MSG_SCN_ENDING_##DIR##_SALTROAD_CONCEDE, GRADO_MSG_SCN_ENDING_##DIR##_SALTROAD_AUTONOMY }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_TRUTH_FULL, GRADO_MSG_SCN_ENDING_##DIR##_TRUTH_LIMITED, GRADO_MSG_SCN_ENDING_##DIR##_TRUTH_SEALED }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_RATION_CAPITAL, GRADO_MSG_SCN_ENDING_##DIR##_RATION_FRONTIER, GRADO_MSG_SCN_ENDING_##DIR##_RATION_EVEN }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_WYVERN_SHIELD, GRADO_MSG_SCN_ENDING_##DIR##_WYVERN_STATE_ARMY, GRADO_MSG_SCN_ENDING_##DIR##_WYVERN_DISBAND_MIN }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_VILLAGE_SELF_RULE, GRADO_MSG_SCN_ENDING_##DIR##_VILLAGE_GARRISON, GRADO_MSG_SCN_ENDING_##DIR##_VILLAGE_MEDIATE }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_MED_FULL, GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_MED_LIMITED, GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_MED_REFUSE }, \
      { GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_DATA_SURRENDER, GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_DATA_JOINT, GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_DATA_RETAIN }, \
    }, \
    { GRADO_MSG_SCN_ENDING_RODERICH_KILLED, \
      GRADO_MSG_SCN_ENDING_##DIR##_RODERICH_CAPTURED, \
      GRADO_MSG_SCN_ENDING_##DIR##_RODERICH_EXILED }, \
    GRADO_MSG_SCN_ENDING_##DIR##_RETREAT_DUESSEL, \
    GRADO_MSG_SCN_ENDING_##DIR##_RETREAT_NATASHA, \
}

static const struct DirEndingMsgs kDirMsgs[4] = {
    INIT_DIR_MSGS(CENTRAL),
    INIT_DIR_MSGS(AUTONOMY),
    INIT_DIR_MSGS(FOREIGN),
    INIT_DIR_MSGS(RECKONING),
};

static const u16 kLundMsgs[3] = {
    GRADO_MSG_SCN_ENDING_LUND_EXPOSED,
    GRADO_MSG_SCN_ENDING_LUND_RESCUED,
    GRADO_MSG_SCN_ENDING_LUND_ABANDONED,
};

static int RunTestAll14OverlayDomains(void)
{
    int dir, v, other, dom, rMask;
    int runs = 0;

    for (dir = GRADO_DIR_CENTRAL; dir <= GRADO_DIR_RECKONING; dir++)
    {
        const struct DirEndingMsgs * dm = &kDirMsgs[dir - 1];
        struct ExecTrace tr;
        u16 endVal = 0;

        /* Domain 1: TRANSITION (3) */
        for (v = 0; v < 3; v++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_RecordTransition(kTransitionSyms[v], GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
            memset(&tr, 0, sizeof(tr));
            RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
            EXPECT(tr.hitCredits == 1);
            EXPECT(CountTextShown(&tr, dm->open) == 1 && CountTextShown(&tr, dm->talk) == 1
                && CountTextShown(&tr, dm->intro) == 1 && CountTextShown(&tr, dm->close) == 1);
            for (other = 0; other < 3; other++)
                EXPECT(CountTextShown(&tr, dm->transition[other]) == (other == v ? 1 : 0));
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endVal) == GRADO_STATE_VALUE_VALID && endVal == (u16)dir);
            runs++;
        }

        /* Domains 2..10: Each of the 9 prior 3-way choices independently */
        for (dom = 0; dom < 9; dom++)
        {
            for (v = 1; v <= 3; v++)
            {
                ResetTestWorld(GRADO_CHAPTER_CHFINAL);
                EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
                EXPECT(GradoState_WriteSymbol(kNineChoiceSyms[dom], GRADO_CHAPTER_CHFINAL, (u16)v) == GRADO_STATE_VALUE_VALID);
                memset(&tr, 0, sizeof(tr));
                RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
                EXPECT(tr.hitCredits == 1);
                for (other = 0; other < 3; other++)
                    EXPECT(CountTextShown(&tr, dm->choices[dom][other]) == (other == (v - 1) ? 1 : 0));
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endVal) == GRADO_STATE_VALUE_VALID && endVal == (u16)dir);
                runs++;
            }
        }

        /* Domain 11: STATE-RODERICH (3) + shared post-Roderich line */
        for (v = GRADO_RODERICH_KILLED; v <= GRADO_RODERICH_EXILED; v++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, (u16)v) == GRADO_STATE_VALUE_VALID);
            memset(&tr, 0, sizeof(tr));
            RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
            EXPECT(tr.hitCredits == 1);
            for (other = 0; other < 3; other++)
                EXPECT(CountTextShown(&tr, dm->roderich[other]) == (other == (v - 1) ? 1 : 0));
            EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_RODERICH_SHARED) == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endVal) == GRADO_STATE_VALUE_VALID && endVal == (u16)dir);
            runs++;
        }

        /* Domain 12: STATE-LUND (3) */
        for (v = GRADO_LUND_CAPTURED; v <= GRADO_LUND_ABANDONED; v++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, (u16)v) == GRADO_STATE_VALUE_VALID);
            memset(&tr, 0, sizeof(tr));
            RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
            EXPECT(tr.hitCredits == 1);
            for (other = 0; other < 3; other++)
                EXPECT(CountTextShown(&tr, kLundMsgs[other]) == (other == (v - 1) ? 1 : 0));
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endVal) == GRADO_STATE_VALUE_VALID && endVal == (u16)dir);
            runs++;
        }

        /* Domain 13: FLAG-CH18X-OPEN (2: absent vs open) */
        for (v = 0; v <= 1; v++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
            if (v)
                EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH17, 1) == GRADO_STATE_VALUE_VALID);
            memset(&tr, 0, sizeof(tr));
            RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
            EXPECT(tr.hitCredits == 1);
            EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CH18X_OPEN) == (v ? 1 : 0));
            EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CH18X_ABSENT) == (v ? 0 : 1));
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endVal) == GRADO_STATE_VALUE_VALID && endVal == (u16)dir);
            runs++;
        }

        /* Domain 14: All 16 (2^4) core-retirement bitmasks */
        for (rMask = 0; rMask < 16; rMask++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
            if (rMask & 1) EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_DUESSEL, GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
            if (rMask & 2) EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL,   GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
            if (rMask & 4) EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG,  GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
            if (rMask & 8) EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
            memset(&tr, 0, sizeof(tr));
            RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
            EXPECT(tr.hitCredits == 1);
            EXPECT(CountTextShown(&tr, dm->retDuessel) == ((rMask & 1) ? 1 : 0));
            EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_RETREAT_KNOLL)  == ((rMask & 2) ? 1 : 0));
            EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_RETREAT_CORMAG) == ((rMask & 4) ? 1 : 0));
            EXPECT(CountTextShown(&tr, dm->retNatasha) == ((rMask & 8) ? 1 : 0));
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endVal) == GRADO_STATE_VALUE_VALID && endVal == (u16)dir);
            runs++;
        }

        /* Full-overlay simultaneous run: all 14 domains active at once -> exact 22 boxes & zero other-direction leaks! */
        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_RecordTransition(GRADO_FLAG_CH18_TRANSITION_SMOOTH, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
        for (dom = 0; dom < 9; dom++)
            EXPECT(GradoState_WriteSymbol(kNineChoiceSyms[dom], GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, GRADO_RODERICH_EXILED) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, GRADO_LUND_ABANDONED) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH17, 1) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_DUESSEL, GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL,   GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG,  GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
        EXPECT(tr.hitCredits == 1);
        EXPECT(tr.textCount == 22);
        for (other = 0; other < 4; other++)
        {
            if (other == (dir - 1)) continue;
            EXPECT(CountTextShown(&tr, kDirMsgs[other].open) == 0);
            EXPECT(CountTextShown(&tr, kDirMsgs[other].talk) == 0);
            EXPECT(CountTextShown(&tr, kDirMsgs[other].intro) == 0);
            EXPECT(CountTextShown(&tr, kDirMsgs[other].close) == 0);
        }
        runs++;
    }

    return runs;
}

/* =========================================================================
 * 4. TEST-END-COUNTRY / TEST-END-CHAR / TEST-END-PAIR:
 *    All 4 national + 26 solo + 44 paired = 74 endings via REAL providers/ending_details.c!
 * ========================================================================= */
static const u8 kPlayablePids[26] = {
    GRADO_CHAR_AMELIA,   GRADO_CHAR_DUESSEL,  GRADO_CHAR_KNOLL,    GRADO_CHAR_CORMAG,
    GRADO_CHAR_NATASHA,  GRADO_CHAR_ODO,      GRADO_CHAR_REVA,     GRADO_CHAR_REIN,
    GRADO_CHAR_ELNA,     GRADO_CHAR_FALK,     GRADO_CHAR_PERRIN,   GRADO_CHAR_VERA,
    GRADO_CHAR_HALRIC,   CHARACTER_GERIK,     CHARACTER_TETHYS,    CHARACTER_MARISA,
    CHARACTER_VANESSA,   CHARACTER_FRANZ,     CHARACTER_NEIMI,     CHARACTER_COLM,
    CHARACTER_SALEH,     CHARACTER_EWAN,      CHARACTER_ARTUR,     CHARACTER_LARACHEL,
    CHARACTER_DOZLA,     CHARACTER_TANA,
};

static struct Unit * AddHostBlueUnit(u8 pid)
{
    struct Unit * u = AllocUnitForFaction(FACTION_BLUE);
    EXPECT(u != NULL);
    u->pCharacterData = GetCharacterData(pid);
    EXPECT(u->pCharacterData != NULL);
    u->pClassData = &sTestClassData[u->pCharacterData->defaultClass];
    u->level = 15;
    u->maxHP = 40;
    u->curHP = 40;
    return u;
}

static void SetARankBetween(struct Unit * a, struct Unit * b)
{
    int idxA = GetUnitSupporterNum(a, b->pCharacterData->number);
    int idxB = GetUnitSupporterNum(b, a->pCharacterData->number);
    EXPECT(idxA >= 0 && idxB >= 0);
    a->supports[idxA] = SUPPORT_EXP_A;
    b->supports[idxB] = SUPPORT_EXP_A;
}

static void RunTestEndCharAndPair74(int * outSolo, int * outPaired)
{
    int i, soloCount = 0, pairedCount = 0;
    const struct CharacterEndingEnt * ent;

    /* A. All 26 solo endings reachable + Amelia/4-core/21-other defeat policies */
    for (i = 0; i < 26; i++)
    {
        u8 pid = kPlayablePids[i];
        struct CharacterEndingProc proc;
        struct EndingBattleTextProc tproc;
        struct Unit * u;

        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL) == GRADO_STATE_VALUE_VALID);
        u = AddHostBlueUnit(pid);
        memset(&proc, 0, sizeof(proc));
        proc.pCharacterEnding = gCharacterEndingsByRoute[0];
        proc.pCharacterEndingBkp = gCharacterEndingsByRoute[0];
        sLastProcGotoLabel = -1;
        LoadNextCharacterEnding(&proc);
        EXPECT(sLastProcGotoLabel != 100);
        EXPECT(proc.pCharacterEnding->type == CHARACTER_ENDING_SOLO && proc.pCharacterEnding->pidA == pid);
        EXPECT(GetPidTitleTextId(pid) != 0);

        memset(&tproc, 0, sizeof(tproc));
        tproc.pCharacterEnding = proc.pCharacterEnding;
        tproc.unitA = proc.unitA;
        EndingBattleInitText(&tproc);
        EXPECT(tproc.str != NULL && tproc.str[0] != '\0');
        soloCount++;

        if (pid == GRADO_CHAR_AMELIA)
        {
            EXPECT((u->pCharacterData->attributes & CA_LORD) != 0);
            EXPECT(GetPidDefeatType(pid) == DEFEAT_DIED);
            EXPECT(GradoEnding_GetPermadeathEpitaphTextId(pid) == 0);
        }
        else if (GradoEnding_IsCoreRetreaterPid(pid))
        {
            EXPECT(GetPidDefeatType(pid) == DEFEAT_WOUNDED_REMAINED);
            EXPECT(GradoEnding_GetPermadeathEpitaphTextId(pid) == 0);
        }
        else
        {
            const char * deadStr;
            const char * expectedEpitaph;
            char deadCopy[512];
            EXPECT(GetPidDefeatType(pid) == DEFEAT_DIED);
            EXPECT(GradoEnding_GetPermadeathEpitaphTextId(pid) != 0);
            u->state |= US_DEAD;
            sHostBwlStats[pid].deathLoc = 2;
            deadStr = GradoEnding_ResolveDisplayedText(proc.pCharacterEnding, u, NULL);
            EXPECT(deadStr != NULL);
            snprintf(deadCopy, sizeof(deadCopy), "%s", deadStr);
            expectedEpitaph = GetStringFromIndex(GradoEnding_GetPermadeathEpitaphTextId(pid));
            EXPECT(expectedEpitaph != NULL && expectedEpitaph[0] != '\0');
            EXPECT(strstr(deadCopy, expectedEpitaph) != NULL);
        }
    }
    EXPECT(soloCount == 26);

    /* B. All 44 paired endings reachable via real providers/ending_details.c + src/bmreliance.c */
    for (ent = gCharacterEndingsByRoute[0]; ent->type != CHARACTER_ENDING_NONE; ent++)
    {
        struct CharacterEndingProc proc;
        struct EndingBattleTextProc tproc;
        struct Unit * ua;
        struct Unit * ub;
        int dir;

        if (ent->type != CHARACTER_ENDING_PAIRED)
            continue;

        for (dir = GRADO_DIR_CENTRAL; dir <= GRADO_DIR_RECKONING; dir++)
        {
            ResetTestWorld(GRADO_CHAPTER_CHFINAL);
            EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)dir) == GRADO_STATE_VALUE_VALID);
            ua = AddHostBlueUnit(ent->pidA);
            ub = AddHostBlueUnit(ent->pidB);
            SetARankBetween(ua, ub);

            memset(&proc, 0, sizeof(proc));
            proc.pCharacterEnding = gCharacterEndingsByRoute[0];
            proc.pCharacterEndingBkp = gCharacterEndingsByRoute[0];
            sLastProcGotoLabel = -1;
            LoadNextCharacterEnding(&proc);
            EXPECT(sLastProcGotoLabel != 100);
            EXPECT(proc.pCharacterEnding->type == CHARACTER_ENDING_PAIRED);
            EXPECT(proc.pCharacterEnding->pidA == ent->pidA && proc.pCharacterEnding->pidB == ent->pidB);

            memset(&tproc, 0, sizeof(tproc));
            tproc.pCharacterEnding = proc.pCharacterEnding;
            tproc.unitA = proc.unitA;
            tproc.unitB = proc.unitB;
            EndingBattleInitText(&tproc);
            EXPECT(tproc.str != NULL && tproc.str[0] != '\0');

            /* Next call MUST finish (both solo cards replaced by the paired card!) */
            sLastProcGotoLabel = -1;
            LoadNextCharacterEnding(&proc);
            EXPECT(sLastProcGotoLabel == 100);
        }
        pairedCount++;
    }
    EXPECT(pairedCount == 44);

    /* C. Mixed full-roster cardinality invariant: every unit appears on EXACTLY ONE card!
     *    - Pair 1: Amelia x Duessel (A-rank, both alive -> 1 paired card)
     *    - Pair 2: Rein x Reva (A-rank, both alive -> 1 paired card)
     *    - Pair 3: Knoll x Natasha (A-rank, Knoll RETIRED -> disqualified! Knoll retired solo + Natasha alive solo!)
     *    - Dead non-core: Odo (US_DEAD -> 1 solo permadeath card)
     *    - All other 19 alive solo units -> 19 solo cards
     *    Total cards = 2 paired (4 chars) + 22 solo (22 chars) = 24 cards covering all 26 chars exactly once! */
    {
        struct CharacterEndingProc proc;
        int seen[0x100];
        int cards = 0, pairedCards = 0, soloCards = 0;

        memset(seen, 0, sizeof(seen));
        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_AUTONOMY) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CHFINAL, 1) == GRADO_STATE_VALUE_VALID);

        for (i = 0; i < 26; i++)
            AddHostBlueUnit(kPlayablePids[i]);

        SetARankBetween(GetUnitFromCharId(GRADO_CHAR_AMELIA), GetUnitFromCharId(GRADO_CHAR_DUESSEL));
        SetARankBetween(GetUnitFromCharId(GRADO_CHAR_REIN), GetUnitFromCharId(GRADO_CHAR_REVA));
        SetARankBetween(GetUnitFromCharId(GRADO_CHAR_KNOLL), GetUnitFromCharId(GRADO_CHAR_NATASHA));
        GetUnitFromCharId(GRADO_CHAR_ODO)->state |= US_DEAD;

        memset(&proc, 0, sizeof(proc));
        proc.pCharacterEnding = gCharacterEndingsByRoute[0];
        proc.pCharacterEndingBkp = gCharacterEndingsByRoute[0];

        for (;;)
        {
            sLastProcGotoLabel = -1;
            LoadNextCharacterEnding(&proc);
            if (sLastProcGotoLabel == 100)
                break;
            cards++;
            if (proc.pCharacterEnding->type == CHARACTER_ENDING_PAIRED)
            {
                pairedCards++;
                seen[proc.pCharacterEnding->pidA]++;
                seen[proc.pCharacterEnding->pidB]++;
            }
            else
            {
                EXPECT(proc.pCharacterEnding->type == CHARACTER_ENDING_SOLO);
                soloCards++;
                seen[proc.pCharacterEnding->pidA]++;
            }
            EXPECT(cards <= 30);
        }

        EXPECT(pairedCards == 2);
        EXPECT(soloCards == 22);
        EXPECT(cards == 24);
        for (i = 0; i < 26; i++)
            EXPECT(seen[kPlayablePids[i]] == 1);
    }

    *outSolo = soloCount;
    *outPaired = pairedCount;
}

/* =========================================================================
 * 5. TEST-STATE-PAIRWISE:
 *    Complete 2-way covering array over all 9 three-way choices (all 324 pairs!)
 *    exercising REAL cross-chapter production C callbacks (CH-03..CH-FINAL)!
 * ========================================================================= */
static int RunTestStatePairwise(int * outPairsCovered)
{
    /* Greedy-constructed deterministic covering array verified mathematically below to cover all 324 pairs. */
    u8 vectors[32][9];
    u8 covered[9][9][3][3];
    int vecCount = 0;
    int pairsCovered = 0;
    int i, j, a, b, v;

    memset(covered, 0, sizeof(covered));

    /* Seed with the 3 uniform boundary vectors (all 1s, all 2s, all 3s) */
    for (v = 0; v < 3; v++)
    {
        for (i = 0; i < 9; i++)
            vectors[vecCount][i] = (u8)(v + 1);
        for (i = 0; i < 9; i++)
            for (j = i + 1; j < 9; j++)
                if (!covered[i][j][v][v]) { covered[i][j][v][v] = 1; pairsCovered++; }
        vecCount++;
    }

    /* Greedily add vectors maximizing newly covered (var_i, var_j, val_a, val_b) pairs until 324/324! */
    while (pairsCovered < 324)
    {
        u8 cand[9];
        int k;
        EXPECT(vecCount < 32);

        /* Find first uncovered pair to anchor this vector */
        int anchorI = -1, anchorJ = -1, anchorA = 0, anchorB = 0;
        for (i = 0; i < 9 && anchorI < 0; i++)
            for (j = i + 1; j < 9 && anchorI < 0; j++)
                for (a = 0; a < 3 && anchorI < 0; a++)
                    for (b = 0; b < 3 && anchorI < 0; b++)
                        if (!covered[i][j][a][b]) { anchorI = i; anchorJ = j; anchorA = a; anchorB = b; }

        EXPECT(anchorI >= 0);
        memset(cand, 0, sizeof(cand));
        cand[anchorI] = (u8)(anchorA + 1);
        cand[anchorJ] = (u8)(anchorB + 1);

        for (k = 0; k < 9; k++)
        {
            int bestVal = 1, bestGain = -1;
            if (cand[k] != 0) continue;
            for (v = 1; v <= 3; v++)
            {
                int gain = 0;
                for (i = 0; i < 9; i++)
                {
                    if (cand[i] == 0) continue;
                    if (i < k) gain += !covered[i][k][cand[i] - 1][v - 1];
                    else gain += !covered[k][i][v - 1][cand[i] - 1];
                }
                if (gain > bestGain) { bestGain = gain; bestVal = v; }
            }
            cand[k] = (u8)bestVal;
        }

        memcpy(vectors[vecCount], cand, 9);
        for (i = 0; i < 9; i++)
            for (j = i + 1; j < 9; j++)
                if (!covered[i][j][cand[i] - 1][cand[j] - 1])
                {
                    covered[i][j][cand[i] - 1][cand[j] - 1] = 1;
                    pairsCovered++;
                }
        vecCount++;
    }
    EXPECT(pairsCovered == 324);

    /* Execute REAL cross-chapter callbacks for EVERY covering-array vector! */
    for (v = 0; v < vecCount; v++)
    {
        const u8 * c = vectors[v];
        u16 leg = c[0], renais = c[1], salt = c[2], truth = c[3], ration = c[4];
        u16 wyv = c[5], village = c[6], med = c[7], data = c[8];
        u16 dir = (u16)((v % 4) + 1);
        int ch03Red, ch12Before, ch12After, ch14Red, ch16Red, chFinalRed;
        struct Unit * refU;
        struct Unit * medNpc;
        struct ExecTrace tr;
        u32 goldBefore;

        /* 1. CH-03 callback (STATE-LEGITIMACY == LOCAL spawns extra holdout wyvern at (13,2): 9 -> 10) */
        ResetTestWorld(CHAPTER_L_3);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, leg) == GRADO_STATE_VALUE_VALID);
        GradoCh03_InitOpeningState();
        ch03Red = CountFactionUnits(FACTION_RED);
        EXPECT(ch03Red == ((leg == GRADO_LEGITIMACY_LOCAL) ? 10 : 9));
        EXPECT(HasRedUnitAt(GRADO_CHAR_CH03_HOLDOUT_WYVERN, CLASS_WYVERN_RIDER, 13, 2)
            == (leg == GRADO_LEGITIMACY_LOCAL));

        /* 2. CH-11 callback (STATE-RENAIS == FULL grants +1,000G subsidy once) */
        ResetTestWorld(GRADO_CHAPTER_CH11);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH11, renais) == GRADO_STATE_VALUE_VALID);
        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh11_PayPostPrepSubsidy();
        GradoCh11_PayPostPrepSubsidy(); /* idempotent */
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + ((renais == GRADO_RENAIS_FULL) ? 1000u : 0u));

        /* 3. CH-12 callback (STATE-TRUTH == FULL suppresses Turn 6 phantom summon wave) */
        ResetTestWorld(GRADO_CHAPTER_CH12);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH12, truth) == GRADO_STATE_VALUE_VALID);
        GradoCh12_InitOpeningState();
        ch12Before = CountFactionUnits(FACTION_RED);
        GradoCh12_SummonPhantomWave(6);
        ch12After = CountFactionUnits(FACTION_RED);
        if (truth == GRADO_TRUTH_FULL)
            EXPECT(ch12After == ch12Before);
        else
            EXPECT(ch12After > ch12Before);

        /* 4. CH-13 callback (STATE-RATION controls mountain refugee HP: 24 / 20 / 16) */
        ResetTestWorld(GRADO_CHAPTER_CH13);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH13, ration) == GRADO_STATE_VALUE_VALID);
        GradoCh13_InitOpeningState();
        refU = GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE);
        EXPECT(refU != NULL);
        EXPECT(refU->maxHP == ((ration == GRADO_RATION_FRONTIER) ? 24 : (ration == GRADO_RATION_EVEN ? 20 : 16)));

        /* 5. CH-14 callback (STATE-SALTROAD == SUPPRESS spawns extra hostile restorationist) */
        ResetTestWorld(GRADO_CHAPTER_CH14);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH14, salt) == GRADO_STATE_VALUE_VALID);
        GradoCh14_InitOpeningState();
        ch14Red = CountFactionUnits(FACTION_RED);
        if (salt == GRADO_SALTROAD_SUPPRESS)
            EXPECT(ch14Red == 15);
        else
            EXPECT(ch14Red == 14);

        /* 6. CH-16 callbacks (RAUSTEN_MED -> evacuee HP, WYVERN==SHIELD -> +500G, RAUSTEN_DATA==RETAIN -> extra Gorgon) */
        ResetTestWorld(GRADO_CHAPTER_CH16);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH16, med) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH16, GRADO_MEDNET_WEAK) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH16, wyv) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH16, data) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoCh16_ComputeEvacueeHp() == ((med == GRADO_RAUSTEN_MED_FULL) ? 26 : (med == GRADO_RAUSTEN_MED_REFUSE ? 16 : 20)));
        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh16_InitOpeningState();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + ((wyv == GRADO_WYVERN_SHIELD) ? 500u : 0u));
        ch16Red = CountFactionUnits(FACTION_RED);
        EXPECT(ch16Red == ((data == GRADO_RAUSTEN_DATA_RETAIN) ? 14 : 13));

        /* 7. CH-FINAL opening (FEAT-DREAM-READ + Med NPC) + full EventScr ending overlays + Village ending card! */
        ResetTestWorld(GRADO_CHAPTER_CHFINAL);
        for (i = 0; i < 9; i++)
            EXPECT(GradoState_WriteSymbol(kNineChoiceSyms[i], GRADO_CHAPTER_CHFINAL, c[i]) == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, dir) == GRADO_STATE_VALUE_VALID);
        GradoChFinal_InitOpeningState();
        medNpc = GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC);
        if (med == GRADO_RAUSTEN_MED_REFUSE) EXPECT(medNpc == NULL);
        else EXPECT(medNpc != NULL);
        chFinalRed = CountFactionUnits(FACTION_RED);
        EXPECT(chFinalRed == 13 + (truth == GRADO_TRUTH_SEALED) + (ration == GRADO_RATION_CAPITAL) + (data == GRADO_RAUSTEN_DATA_RETAIN));
        EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_GORGON, 4, 2) == (truth == GRADO_TRUTH_SEALED));
        EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_WIGHT, 20, 5) == (ration == GRADO_RATION_CAPITAL));
        EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_MOGALL, 14, 4) == (data == GRADO_RAUSTEN_DATA_RETAIN));

        /* Real CH-FINAL ending EventScr emits all 9 exact choice overlays! */
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
        EXPECT(tr.hitCredits == 1);
        for (i = 0; i < 9; i++)
            EXPECT(CountTextShown(&tr, kDirMsgs[dir - 1].choices[i][c[i] - 1]) == 1);

        /* Real STATE-VILLAGE ending card overlay on Reva solo ending! */
        {
            struct CharacterEndingEnt revaEnt = { CHARACTER_ENDING_SOLO, GRADO_CHAR_REVA, CHARACTER_NONE, GRADO_MSG_END_SOLO_REVA };
            struct Unit * reva = AddHostBlueUnit(GRADO_CHAR_REVA);
            int tid = GradoEnding_ResolveEndingTextId(&revaEnt, reva, NULL);
            if (village == GRADO_VILLAGE_SELF) EXPECT(tid == GRADO_MSG_END_SOLO_REVA_SELF);
            else if (village == GRADO_VILLAGE_GARRISON) EXPECT(tid == GRADO_MSG_END_SOLO_REVA_GARRISON);
            else EXPECT(tid == GRADO_MSG_END_SOLO_REVA);
        }
    }

    *outPairsCovered = pairsCovered;
    return vecCount;
}

int main(void)
{
    int comb = RunTestEndAll78732();
    int reach = RunTestStateReachabilityAndRecovery();
    int overlayRuns = RunTestAll14OverlayDomains();
    int soloCount = 0, pairedCount = 0;
    int pairsCovered = 0;
    int pairwiseVecs;

    RunTestEndCharAndPair74(&soloCount, &pairedCount);
    pairwiseVecs = RunTestStatePairwise(&pairsCovered);

    printf(
        "{\n"
        "  \"status\": \"ok\",\n"
        "  \"national_combinations_verified\": %d,\n"
        "  \"reachability_vectors_verified\": %d,\n"
        "  \"overlay_domains_verified\": 14,\n"
        "  \"overlay_bytecode_runs\": %d,\n"
        "  \"pairwise_vectors_verified\": %d,\n"
        "  \"pairwise_interactions_covered\": %d,\n"
        "  \"exiled_no_replay_verified\": true,\n"
        "  \"lund_abandoned_recovery_verified\": true,\n"
        "  \"missing_direction_reopen_verified\": true,\n"
        "  \"ending_scenes_national\": 4,\n"
        "  \"ending_scenes_character\": %d,\n"
        "  \"ending_scenes_paired\": %d,\n"
        "  \"ending_scenes_total\": %d,\n"
        "  \"tests\": [\n"
        "    \"TEST-END-ALL\",\n"
        "    \"TEST-STATE-REACHABILITY\",\n"
        "    \"TEST-STATE-OVERLAY\",\n"
        "    \"TEST-END-OVERLAY\",\n"
        "    \"TEST-END-COUNTRY\",\n"
        "    \"TEST-END-CHAR\",\n"
        "    \"TEST-END-PAIR\",\n"
        "    \"TEST-STATE-PAIRWISE\"\n"
        "  ]\n"
        "}\n",
        comb,
        reach,
        overlayRuns,
        pairwiseVecs,
        pairsCovered,
        soloCount,
        pairedCount,
        4 + soloCount + pairedCount
    );
    return 0;
}
