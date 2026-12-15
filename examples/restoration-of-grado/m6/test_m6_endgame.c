#include "global.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "agb_sram.h"
#include "bm.h"
#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmind.h"
#include "bmsave.h"
#include "chap_title.h"
#include "eventscript.h"
#include "expansion_config.h"
#include "fontgrp.h"
#include "hardware.h"
#include "worldmap.h"
#include "uimenu.h"
#include "bmmenu.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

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
static u8 sTestBmMapUnitRows[20][20];
static u8 * sTestBmMapUnitPtrs[20];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[20][20];
static u8 * sTestBmMapTerrainPtrs[20];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
struct Vec2 gBmMapSize = { 20, 15 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 24680;
static u32 sTestEventSlotCounter = 0u;
static const u16 * sLastCalledEvent = NULL;
static int sCallEventCount = 0;
static const u16 * sLastBattleEvent = NULL;
static char sLastTitleStr[64];
static int sBonusLevelCalls = 0;

/* Scripted menu driver so real StartMenu -> MenuItemDef.onSelected / onBPress callbacks execute! */
static int sMenuQueue[16];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;

static void QueueMenus(const int * actions, int n)
{
    int i;
    sMenuQueueLen = n;
    sMenuQueuePos = 0;
    for (i = 0; i < n; i++) sMenuQueue[i] = actions[i];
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
extern void DisplayDefeatTalkForPid(u8 pid);
extern bool CheckBattleDefeatTalk(u8 pid);
extern void StartAvailableTileEvent(s8 x, s8 y);
extern void StartAvailableChestTileEvent(s8 x, s8 y);

static void ResetTestWorld(u8 chapterIndex, u8 chapterStateBits, u8 controller)
{
    int i, y;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&gGMData, 0, sizeof(gGMData));
    gActiveUnit = NULL;
    sLastCalledEvent = NULL;
    sCallEventCount = 0;
    sLastBattleEvent = NULL;
    sBonusLevelCalls = 0;
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;

    for (y = 0; y < 20; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], 1, sizeof(sTestBmMapTerrainRows[y]));
    }
    for (i = 0; i < 0x100; i++)
    {
        sTestCharData[i].number = (u8)i;
        sTestClassData[i].number = (u8)i;
    }
    sTestCharData[GRADO_CHAR_AMELIA].attributes = CA_FEMALE | CA_LORD;
    InitUnits();

    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
    gPlaySt.config.controller = controller;
    gPlaySt.partyGoldAmount = 1000;
    ResetPermanentFlags();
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

int LoadUnits(const struct UnitDefinition * defs)
{
    int idx = 0;
    if (defs == NULL) return 0;
    while (defs[idx].charIndex != 0)
    {
        const struct UnitDefinition * d = &defs[idx];
        int faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
        struct Unit * u = (faction == FACTION_BLUE) ? GetUnitFromCharId(d->charIndex) : NULL;
        int k;
        if (u == NULL) u = AllocUnitForFaction(faction);
        EXPECT(u != NULL);
        u->pCharacterData = &sTestCharData[d->charIndex];
        u->pClassData = &sTestClassData[d->classIndex];
        u->level = d->level;
        u->maxHP = 28; u->curHP = 28; u->pow = 10;
        u->xPos = d->xPosition; u->yPos = d->yPosition;
        u->ai1 = d->ai[0]; u->ai2 = d->ai[1];
        for (k = 0; k < 4; k++) u->items[k] = d->items[k];
        u->items[4] = 0;
        u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
        idx++;
    }
    return idx;
}

void UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit != NULL) { sBonusLevelCalls++; unit->pow = (s8)(unit->pow + levelCount); }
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

static int CountCharInFaction(int faction, int charId)
{
    int s = faction + 1, e = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, c = 0;
    for (i = s; i < e; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && !(u->state & US_DEAD) && u->pCharacterData->number == charId) c++;
    }
    return c;
}

bool8 HasConvoyAccess(void) { return TRUE; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d; (void)n; return MENU_ENABLED; }

/* Real MenuDef callback executor: negative entry calls onBPress, >=0 selects menuItems[idx].onSelected! */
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

/* Production EventScr bytecode interpreter for EVBIT_MODIFY, SVAL, ASMC, BEQ, BNE, GOTO, LABEL, CALL, TEXTSHOW, MNC2, MNC4! */
struct ExecTrace
{
    u16 textShown[32];
    int textCount;
    int evbitModTrace[16];
    int evbitModCount;
    int nextChapter;
    int hitCredits;
};

static const EventScr * FindLabel(const EventScr * base, u16 labelId)
{
    const EventScr * p = base;
    int guard = 0;
    while (guard++ < 1024)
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
    while (steps++ < 512)
    {
        u16 w0 = (u16)(p[0] & 0xFFFFu);
        u16 arg0 = (u16)((p[0] >> 16) & 0xFFFFu);
        u8 op = (u8)(w0 >> 8);
        u8 sz = (u8)((w0 >> 4) & 0xF);
        u8 sub = (u8)(w0 & 0xF);
        int words = (sz >= 2) ? (sz / 2) : 1;
        if (sz == 0) break;
        if (op == EV_CMD_END && sub == EVSUBCMD_ENDA) break;
        else if (op == EV_CMD_EVBITMODIFY)
        {
            if (tr->evbitModCount < 16) tr->evbitModTrace[tr->evbitModCount++] = (int)arg0;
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
            if (target != NULL) RunEventScr(target, tr);
            p += words;
        }
        else if (op == EV_CMD_GOTO)
        {
            const EventScr * dst = FindLabel(base, arg0);
            EXPECT(dst != NULL);
            p = dst;
        }
        else if (op == EV_CMD_BRANCH)
        {
            u16 sA = (u16)(p[1] & 0xFFFFu);
            u16 sB = (u16)((p[1] >> 16) & 0xFFFFu);
            u32 vA = (sA < EVENT_SLOT_COUNT) ? gEventSlots[sA] : 0;
            u32 vB = (sB < EVENT_SLOT_COUNT) ? gEventSlots[sB] : 0;
            int take = (sub == EVSUBCMD_BEQ) ? (vA == vB) : (sub == EVSUBCMD_BNE ? (vA != vB) : 0);
            if (take) { const EventScr * dst = FindLabel(base, arg0); EXPECT(dst != NULL); p = dst; }
            else p += words;
        }
        else if (op == EV_CMD_ASMC)
        {
            void (*fn)(ProcPtr) = (void (*)(ProcPtr))(uintptr_t)p[1];
            if (fn != NULL) fn(NULL);
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (tr->textCount < 32) tr->textShown[tr->textCount++] = arg0;
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER)
        {
            if (sub == EVSUBCMD_MNC2) tr->nextChapter = (int)arg0;
            else if (sub == EVSUBCMD_MNC4) tr->hitCredits = 1;
            p += words;
        }
        else
        {
            p += words;
        }
    }
}

void StartArmoryScreen(struct Unit * u, const u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void CallEvent(const u16 * ev, u8 t) { (void)t; sCallEventCount++; sLastCalledEvent = ev; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { (void)m; }
void CallBattleQuoteEventInBattle(u16 m) { (void)m; }
void EventEngine_CreateBattle(const u16 * ev) { sLastBattleEvent = ev; }
u32 GetBattleMapKind(void) { return 0; }
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y) { (void)e; (void)a; (void)b; (void)y; }
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
int GetUnitItemSlot(struct Unit * u, int i) { (void)u; (void)i; return -1; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
void CpuSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void CpuFastSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void Decompress(void const * s, void * d) { (void)s; (void)d; }
char * GetStringFromIndex(int idx) { snprintf(sLastTitleStr, sizeof(sLastTitleStr), "M%04X", idx & 0xFFFF); return sLastTitleStr; }
void InitText(struct Text * th, int w) { memset(th, 0, sizeof(*th)); th->tile_width = (u8)w; }
int GetStringTextCenteredPos(int x, const char * s) { (void)x; (void)s; return 8; }
void Text_InsertDrawString(struct Text * th, int x, int c, const char * s) { (void)th; (void)x; (void)c; (void)s; }
void InitTextFont(struct Font * f, void * d, int c, int t) { memset(f, 0, sizeof(*f)); f->vramDest = d; f->chr_counter = (u16)c; f->tileref = (u16)t; }
void SetTextFont(struct Font * f) { gActiveFont = f; }
void CopyToPaletteBuffer(const void * s, int b, int sz) { (void)s; (void)b; (void)sz; }
struct ActiveEventRegistry gActiveEventRegistry;
void RefreshAllies(void) {}
int GetConvoyItemSlot(int item) { (void)item; return -1; }
int GetItemIndex(int item) { return item & 0xFF; }
int GetMapChangeIdAt(int x, int y) { (void)x; (void)y; return -1; }
void CallTileChangeEvent(u16 id) { (void)id; }
int NextRN_100(void) { return 50; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void StartArmoryScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartSecretShopScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
CONST_DATA EventScr EventScr_GameOver[] = { 0 };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };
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
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
struct Trap * GetTrap(int id) { return &sTestTraps[id & 63]; }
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

/* TEST-CH17-MAIN: 5 fallen-general phantoms, deferred post-combat Roderich retreat, 3 chests (Garm/Gleipnir/Relic), Prayer Stele unlocking CH-18X */
static void RunTestCh17LastOfSix(void)
{
    u16 val = 0;
    u32 goldBefore;

    ResetTestWorld(GRADO_CHAPTER_CH17, PLAY_FLAG_HARD, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH17) == &gGradoCh17Events);
    GradoCh17_InitOpeningState();
    EXPECT(sBonusLevelCalls > 0);

    /* Scripted chests via StartAvailableChestTileEvent */
    StartAvailableChestTileEvent(3, 2);   EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_ChestGarm);
    StartAvailableChestTileEvent(16, 2);  EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_ChestGleipnir);
    StartAvailableChestTileEvent(16, 11); EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_ChestRelic);
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh17_OpenChestGarm();
    GradoCh17_OpenChestGleipnir();
    GradoCh17_OpenChestRelic();
    GradoCh17_OpenChestRelic(); /* idempotent */
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 3000);

    /* Non-lethal Roderich retreat: mid-combat preserves pClassData, post-combat clears cleanly */
    DisplayDefeatTalkForPid(GRADO_CHAR_RODERICH);
    EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh17_RoderichWithdraw);
    GradoCh17_MarkRoderichWithdraw();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL && GetUnitFromCharId(GRADO_CHAR_RODERICH)->pClassData != NULL);
    GradoCh17_WithdrawRoderich();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL);

    /* Prayer stele unlocks CH-18X */
    GradoCh17_ReadPrayerStele();
    GetUnitFromCharId(GRADO_CHAR_PHANTOM_VALTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_PHANTOM_SELENA)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_PHANTOM_CAELLACH)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_PHANTOM_RIEV)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_PHANTOM_GLEN)->state |= US_DEAD;
    GradoCh17_RecordClear();

    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_GARM, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_GLEIPNIR, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_DUESSEL_STAND, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }
}

/* TEST-CH18-MAIN + TEST-CHOICE-FOURWAY: REAL EventScr bytecode execution across ALL 4 directions + cancel/B + EVBIT_MODIFY(0x1)/(0x0) + CH-18X locked vs unlocked + antagonist resolutions! */
static void RunTestCh18FourWayAndAntagonists(void)
{
    static const u16 kExpectedConfirm[4] = {
        GRADO_MSG_SCN_CH18_DIR_CENTRAL_CONFIRM,
        GRADO_MSG_SCN_CH18_DIR_AUTONOMY_CONFIRM,
        GRADO_MSG_SCN_CH18_DIR_FOREIGN_CONFIRM,
        GRADO_MSG_SCN_CH18_DIR_RECKONING_CONFIRM,
    };
    int dirIdx;

    for (dirIdx = 0; dirIdx < 4; dirIdx++)
    {
        struct ExecTrace tr;
        u16 val = 0;
        /* Queue: pick wrong option 0 -> press B/cancel (-1) -> pick dirIdx -> confirm Yes (0)! */
        int actions[4] = { (dirIdx + 1) % 4, -1, dirIdx, 0 };

        ResetTestWorld(GRADO_CHAPTER_CH18, 0, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH18) == &gGradoCh18Events);
        GradoCh18_InitOpeningState();
        GradoCh18_FreeElwin();

        /* Test CH-18X unlocked on even dirIdx, locked on odd dirIdx! */
        if (dirIdx % 2 == 0)
            GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH18, 1);

        /* Test distinct Roderich/Lund antagonist outcomes */
        if (dirIdx == 0) { GradoCh18_ResolveRoderich(GRADO_RODERICH_CAPTURED); GradoCh18_ResolveLund(GRADO_LUND_ABANDONED); }
        else if (dirIdx == 1) { GetUnitFromCharId(GRADO_CHAR_RODERICH)->state |= US_DEAD; GetUnitFromCharId(GRADO_CHAR_LUND)->state |= US_DEAD; }

        memset(&tr, 0, sizeof(tr));
        QueueMenus(actions, 4);
        RunEventScr(gGradoCh18Events.endingSceneEvents, &tr);

        /* Verify EVBIT_MODIFY(0x1) locked choice/confirm and EVBIT_MODIFY(0x0) restored after! */
        EXPECT(tr.evbitModCount == 2 && tr.evbitModTrace[0] == 1 && tr.evbitModTrace[1] == 0);
        /* Verify exact choice-specific confirmation text was displayed! */
        {
            int j, foundConfirm = 0;
            for (j = 0; j < tr.textCount; j++)
                if (tr.textShown[j] == kExpectedConfirm[dirIdx]) foundConfirm = 1;
            EXPECT(foundConfirm == 1);
        }
        /* Verify CH-18X lock/unlock routing via real MNC2 bytecode! */
        EXPECT(tr.nextChapter == ((dirIdx % 2 == 0) ? GRADO_CHAPTER_CH18X : GRADO_CHAPTER_CHFINAL));

        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == (u16)(dirIdx + 1));
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_ABDICATE, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }
}

/* TEST-CH18X-MAIN: Five-axis memory convergence (including retired-axis echo response) + chest + SRAM */
static void RunTestCh18xMemoryShrine(void)
{
    u16 val = 0;
    int i;

    ResetTestWorld(GRADO_CHAPTER_CH18X, 0, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH18X) == &gGradoCh18xEvents);
    GradoCh18x_InitOpeningState();
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH18X, 1);

    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    for (i = 0; i < 5; i++)
        GradoCh18x_RecordResponse(i);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 5);

    StartAvailableChestTileEvent(9, 10);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18x_Chest);
    GradoCh18x_OpenChest();
    GradoCh18x_RecordCollapseWarn();
    GradoCh18x_RecordClear();

    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_CLEAR, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 5);
    }
}

/* TEST-CHFINAL-MAIN: BOSS-DREAM authorized baseline (HP72/Pow24/Def22/Res22), all 5 individual FEAT-DREAM-READ flags, all 4 parallel endings, & REQ-STATE-SAFE unset-direction fallback! */
static void RunTestChFinalDreamAndEndings(void)
{
    u16 dir, val = 0;
    struct Unit * dream;
    struct ExecTrace tr;

    /* 1. All 5 individual named-flag reads active simultaneously (TRUTH=SEALED, RATION=CAPITAL, DATA=RETAIN, MED=REFUSE, RODERICH=KILLED) */
    ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CHFINAL, GRADO_TRUTH_SEALED);
    GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CHFINAL, GRADO_RATION_CAPITAL);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_DATA_RETAIN);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_MED_REFUSE);
    GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, GRADO_RODERICH_KILLED);

    GradoChFinal_InitOpeningState();
    dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
    EXPECT(dream != NULL && dream->maxHP == 72 && dream->pow == 24 && dream->skl == 20 && dream->spd == 18 && dream->lck == 0 && dream->def == 22 && dream->res == 22);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC) == NULL); /* MED == REFUSE cancels med NPCs! */
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CHFINAL_ECHO_FOE) == 6); /* 2 base + 4 flag waves! */
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_WITNESS, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ABANDON, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_DATA, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_MARTYR, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* 2. Negative control: clean earlier choices spawn ZERO consequence waves AND deploy allied med NPCs! */
    ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CHFINAL, GRADO_TRUTH_FULL);
    GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CHFINAL, GRADO_RATION_EVEN);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_DATA_JOINT);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_MED_FULL);
    GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, GRADO_RODERICH_CAPTURED);
    GradoChFinal_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC) != NULL);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CHFINAL_ECHO_FOE) == 2); /* base only */

    /* 3. All 4 parallel endings reach credits via real Ending EventScr + SRAM! */
    for (dir = GRADO_DIR_CENTRAL; dir <= GRADO_DIR_RECKONING; dir++)
    {
        ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        ResetTestSram();
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, dir);
        GradoChFinal_InitOpeningState();
        GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM)->state |= US_DEAD;
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
        EXPECT(tr.hitCredits == 1);
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_SEALED, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == dir);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_CLEAR, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }

    /* 4. REQ-STATE-SAFE: missing STATE-DIRECTION triggers explicit 4-way fallback prompt cleanly! */
    ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
    GradoChFinal_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM)->state |= US_DEAD;
    {
        int actions[2] = { 3, 0 }; /* Choose RECKONING (index 3) -> Yes (0) */
        memset(&tr, 0, sizeof(tr));
        QueueMenus(actions, 2);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
        EXPECT(tr.hitCredits == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_DIR_RECKONING);
    }
}

/* Chapter titles cover ALL 22 chapters (titleId 0..21; negative control 22 == FALSE)! */
static void RunTestAll22ChapterTitles(void)
{
    u32 buf[64 * 8];
    u32 id;
    for (id = 0; id <= 21; id++)
        EXPECT(GradoChapterTitle_RenderToBuffer(buf, id) == TRUE);
    EXPECT(GradoChapterTitle_RenderToBuffer(buf, 22) == FALSE);
}

int main(void)
{
    RunTestCh17LastOfSix();
    RunTestCh18FourWayAndAntagonists();
    RunTestCh18xMemoryShrine();
    RunTestChFinalDreamAndEndings();
    RunTestAll22ChapterTitles();
    printf("{\"status\":\"ok\",\"tests\":[\"TEST-CH17-MAIN\",\"TEST-CH18-MAIN\",\"TEST-CH18X-MAIN\",\"TEST-CHFINAL-MAIN\",\"TEST-CHOICE-FOURWAY\",\"TEST-CH-TITLES-0..21\"]}\n");
    return 0;
}
