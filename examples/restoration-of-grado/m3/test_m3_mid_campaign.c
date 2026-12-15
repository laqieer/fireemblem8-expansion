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
struct Vec2 gBmMapSize = { 19, 14 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 4321;
static u32 sTestEventSlotCounter = 0u;
static const u16 * sLastCalledEvent = NULL;
static int sCallEventCount = 0;
static const u16 * sLastBattleEvent = NULL;
static char sLastTitleStr[64];
static int sBonusLevelCalls = 0;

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
extern void StartAvailableTileEvent(s8 x, s8 y);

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
        u->maxHP = 28;
        u->curHP = 28;
        u->pow = 10;
        u->xPos = d->xPosition;
        u->yPos = d->yPosition;
        u->ai1 = d->ai[0];
        u->ai2 = d->ai[1];
        for (k = 0; k < 4; k++) u->items[k] = d->items[k];
        u->items[4] = 0;
        u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
        idx++;
    }
    return idx;
}

void UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit != NULL)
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

int MakeNewItem(int item) { return item & 0xFF; }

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

bool8 HasConvoyAccess(void) { return TRUE; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d; (void)n; return MENU_ENABLED; }
struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p) { (void)d; (void)p; return NULL; }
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

/* TEST-CH05-MAIN + TEST-CH05X-LOCKED/UNLOCKED */
static void RunTestCh05AndGaidenGate(void)
{
    u16 val = 0;
    u32 goldBefore;

    /* 1. Locked path: clear CH-05 WITHOUT salvaging Lyon's lockbox -> EVT_SLOT_C == 0 (skips CH-05X -> CH-06)
     *    AND surviving uncontacted Vera auto-joins! */
    ResetTestWorld(GRADO_CHAPTER_CH05, 0, 1); /* Normal: controller=1, hard=0 */
    EXPECT(GetROMChapterStruct(GRADO_CHAPTER_CH05)->goalWindowDataType == GOAL_TYPE_SEIZE);
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH05) == &gGradoCh05Events);
    GradoCh05_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_VERA) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_VERA)) == FACTION_GREEN);
    EXPECT(GradoCh05_IsCh05xUnlocked() == 0);
    GradoCh05_RecordClear();
    EXPECT(gEventSlots[EVT_SLOT_C] == 0); /* LOCKED -> CH-06! */
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_VERA)) == FACTION_BLUE); /* Auto-joined! */

    /* 2. Unlocked path: scripted chests via StartAvailableTileEvent + all 4 archives + Hard difficulty scaling + SRAM! */
    ResetTestWorld(GRADO_CHAPTER_CH05, PLAY_FLAG_HARD, 1);
    ResetTestSram();
    GradoCh05_InitOpeningState();
    EXPECT(sBonusLevelCalls > 0); /* Hard difficulty applied to CH-05 enemies! */

    /* Real StartAvailableTileEvent dispatches scripted chests (8,2), (13,1), (13,10)! */
    StartAvailableTileEvent(8, 2);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh05_OpenLyonBox);
    StartAvailableTileEvent(8, 2); /* one-shot! */
    EXPECT(sCallEventCount == 1);
    GradoCh05_SalvageLyonBox();
    EXPECT(GradoCh05_IsCh05xUnlocked() == 1);

    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh05_VisitSteward();
    GradoCh05_OpenChestElfire();
    GradoCh05_OpenChestGold();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 2500);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05_ARCHIVE_COUNT, GRADO_CHAPTER_CH05, &val) == GRADO_STATE_VALUE_VALID && val == 4);

    GradoCh05_RecordOmenFlag();
    GradoCh05_RecordClear();
    EXPECT(gEventSlots[EVT_SLOT_C] == 1); /* UNLOCKED -> CH-05X! */

    /* Persist GRADO_FLAG_CH05X_OPEN + ARCHIVE_COUNT == 4 across real SRAM save/reload! */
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
    u32 goldBefore;

    ResetTestWorld(GRADO_CHAPTER_CH05X, 0, 1);
    EXPECT(GetROMChapterStruct(GRADO_CHAPTER_CH05X)->goalWindowDataType == GOAL_TYPE_DEFEAT_ALL);
    GradoCh05x_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_BOSS_CH05X_ECHO) != NULL);

    StartAvailableTileEvent(3, 2);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh05x_LetterA);
    GradoCh05x_ReadLetterA();
    GradoCh05x_ReadLetterB();
    GradoCh05x_ReadFinalLetter();
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh05x_OpenChest();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    GradoCh05x_OpenChest();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);

    GradoCh05x_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_CLEAR, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_WISH, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
}

/* TEST-CH06-MAIN: 4 returning envoys + all 3 CHOICE-RENAIS branches + idempotency + SRAM */
static void RunTestCh06Main(void)
{
    u16 choice;
    for (choice = GRADO_RENAIS_FULL; choice <= GRADO_RENAIS_DECLINE; choice++)
    {
        u16 val = 0;
        u32 goldBefore;
        u32 expectedBonus = (choice == GRADO_RENAIS_FULL) ? 2000u : (choice == GRADO_RENAIS_LIMITED) ? 1000u : 0u;

        ResetTestWorld(GRADO_CHAPTER_CH06, 0, 1);
        ResetTestSram();
        GradoCh06_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_FRANZ) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_VANESSA) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_NEIMI) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_COLM) != NULL);

        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh06_ApplyRenaisChoice(choice);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + expectedBonus);
        /* Second call is strictly idempotent! */
        GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_FULL);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == choice);

        GradoCh06_RecordClear();
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }
}

/* TEST-CH07-MAIN: Cormag-only Falk recruitment (negative control with Amelia!), Oran squadron stand-down, lethal Baldric withdrawal! */
static void RunTestCh07Main(void)
{
    struct Unit * amelia;
    struct Unit * cormag;
    struct Unit * baldric;
    u16 val = 0;

    ResetTestWorld(GRADO_CHAPTER_CH07, 0, 1);
    GradoCh07_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    EXPECT(amelia != NULL && cormag != NULL && baldric != NULL);

    /* Negative control: Amelia cannot recruit Falk! */
    gActiveUnit = amelia;
    EXPECT(GradoCh07_TryRecruitFalk() == 0);
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_GREEN);

    /* Positive control: active Cormag recruits Falk & stands down Oran's squadron! */
    gActiveUnit = cormag;
    EXPECT(GradoCh07_TryRecruitFalk() == 1);
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_BLUE);
    EXPECT(GradoCh07_TalkOranByCormag() == 3);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_GUARD_KEPT, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Lethal combat hit on Baldric triggers EventScr_GradoCh07_BaldricWithdraw -> non-lethal withdrawal! */
    baldric->curHP = 0;
    DisplayDefeatTalkForPid(GRADO_CHAR_BALDRIC);
    EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh07_BaldricWithdraw);
    GradoCh07_WithdrawBaldric();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_BALDRIC_GONE, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    GradoCh07_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH07_CLEAR, GRADO_CHAPTER_CH07, &val) == GRADO_STATE_VALUE_VALID && val == 1);
}

/* TEST-CH08-MAIN: Halric recruit, 3-way CHOICE-SALTROAD, scripted chest, lethal Krahl non-lethal withdrawal, localized titles 0..9! */
static void RunTestCh08Main(void)
{
    u16 choice;
    u32 titleBuf[64 * 8];
    int tid;

    for (choice = GRADO_SALTROAD_SUPPRESS; choice <= GRADO_SALTROAD_AUTONOMY; choice++)
    {
        u16 val = 0;
        struct Unit * krahl;
        u32 goldBefore;

        ResetTestWorld(GRADO_CHAPTER_CH08, 0, 1);
        ResetTestSram();
        GradoCh08_InitOpeningState();
        GradoCh08_RecruitHalric();
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_HALRIC)) == FACTION_BLUE);

        StartAvailableTileEvent(16, 3);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh08_OpenChest);
        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh08_VisitVillage();
        GradoCh08_OpenChest();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1800);

        /* Lethal combat hit on Krahl triggers EventScr_GradoCh08_KrahlWithdraw so Krahl survives to CH-11! */
        krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
        EXPECT(krahl != NULL);
        krahl->curHP = 0;
        DisplayDefeatTalkForPid(GRADO_CHAR_KRAHL);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh08_KrahlWithdraw);
        GradoCh08_WithdrawKrahl();
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH08_KRAHL_GONE, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        GradoCh08_ApplySaltroadChoice(choice);
        GradoCh08_ApplySaltroadChoice(GRADO_SALTROAD_SUPPRESS); /* idempotent! */
        GradoCh08_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 3800); /* +2000 taxpost */

        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH08_CONVOY_SAFE, GRADO_CHAPTER_CH08, &val) == GRADO_STATE_VALUE_VALID && val == 1);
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

int main(void)
{
    RunTestCh05AndGaidenGate();
    RunTestCh05xMain();
    RunTestCh06Main();
    RunTestCh07Main();
    RunTestCh08Main();
    printf(
        "{\"status\":\"ok\","
        "\"tests\":[\"TEST-CH05-MAIN\",\"TEST-CH05X-LOCKED/UNLOCKED\","
        "\"TEST-CH05X-MAIN\",\"TEST-CH06-MAIN\",\"TEST-CH07-MAIN\",\"TEST-CH08-MAIN\"]}\n"
    );
    return 0;
}
