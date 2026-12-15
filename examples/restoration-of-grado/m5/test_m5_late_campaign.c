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
struct Vec2 gBmMapSize = { 20, 14 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 12345;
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

static int CountCharInFaction(int faction, int charId)
{
    int s = faction + 1;
    int e = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, c = 0;
    for (i = s; i < e; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && !(u->state & US_DEAD) && u->pCharacterData->number == charId)
            c++;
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

/* TEST-CH13-MAIN: Tana auto-join once, ration callback, Cormag old-guard flip, ruin seal + finite surge, Baldric final death, 3-way CHOICE-WYVERN + absence substitution + SRAM */
static void RunTestCh13Wyverns(void)
{
    u16 choice, val = 0;

    for (choice = GRADO_WYVERN_SHIELD; choice <= GRADO_WYVERN_DISBAND; choice++)
    {
        u32 goldBefore;
        struct Unit * ref;
        struct Unit * baldric;

        ResetTestWorld(GRADO_CHAPTER_CH13, PLAY_FLAG_HARD, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH13) == &gGradoCh13Events);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH13, GRADO_RATION_FRONTIER);
        GradoCh13_InitOpeningState();
        EXPECT(sBonusLevelCalls > 0); /* Hard scaling applied */
        EXPECT(GetUnitFromCharId(GRADO_CHAR_TANA) != NULL);
        ref = GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE);
        EXPECT(ref != NULL && ref->maxHP == 24); /* STATE-RATION == FRONTIER callback */

        /* Non-Cormag talk fails and clears EVFLAG_TMP(20) so Cormag can still persuade! */
        SetFlag(EVFLAG_TMP(20));
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        GradoCh13_PersuadeOldGuard();
        EXPECT(gEventSlots[EVT_SLOT_C] == 0 && !CheckFlag(EVFLAG_TMP(20)));
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        GradoCh13_PersuadeOldGuard();
        EXPECT(gEventSlots[EVT_SLOT_C] == 2 && CountCharInFaction(FACTION_GREEN, GRADO_CHAR_CH13_WYVERN_OLD) == 2);

        /* Finite surge T4 spawns 1 monster; sealing ruin blocks T7 surge; non-blue cannot seal! */
        GradoCh13_SpawnFiniteSurge(4);
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH13_MONSTER) == 2);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        GradoCh13_CheckSealRuin();
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        GradoCh13_CheckSealRuin();
        EXPECT(gEventSlots[EVT_SLOT_C] == 1);
        GradoCh13_SpawnFiniteSurge(7);
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH13_MONSTER) == 2); /* sealed! */

        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh13_VisitVillage();
        GradoCh13_VisitVillage();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);

        /* Choice confirm/cancel loop + later Cormag retirement must NEVER rewrite committed choice! */
        GradoCh13_SelectPendingWyvern(GRADO_WYVERN_DISBAND);
        EXPECT(GradoCh13_ConfirmPendingWyvern(FALSE) == FALSE);
        GradoCh13_SelectPendingWyvern(choice);
        EXPECT(GradoCh13_ConfirmPendingWyvern(TRUE) == TRUE);
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH13, 1);
        GradoCh13_ApplyWyvernChoice(GRADO_WYVERN_DISBAND); /* immutable! */

        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        baldric->state |= US_DEAD;
        GradoCh13_RecordOmen();
        GradoCh13_RecordClear();

        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &val) == GRADO_STATE_VALUE_VALID && val == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH13_BALDRIC_DEAD, GRADO_CHAPTER_CH13, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH13_REFUGEE, GRADO_CHAPTER_CH13, &val) == GRADO_STATE_VALUE_VALID && val == 3);
        }
    }

    /* At-event Cormag absence substitutes DISBAND_MIN */
    ResetTestWorld(GRADO_CHAPTER_CH13, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH13, 1);
    GradoCh13_ApplyWyvernChoice(GRADO_WYVERN_SHIELD);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_WYVERN_DISBAND);
}

/* TEST-CH14-MAIN: SALTROAD hostility callback, Lund forgery exposure, Ocean Seal scripted chest, 3-way CHOICE-VILLAGE + SRAM */
static void RunTestCh14Village(void)
{
    u16 choice, val = 0;

    for (choice = GRADO_VILLAGE_SELF; choice <= GRADO_VILLAGE_MEDIATE; choice++)
    {
        u32 goldBefore;

        ResetTestWorld(GRADO_CHAPTER_CH14, 0, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH14) == &gGradoCh14Events);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH14, (choice == GRADO_VILLAGE_SELF) ? GRADO_SALTROAD_SUPPRESS : GRADO_SALTROAD_AUTONOMY);
        GradoCh14_InitOpeningState();
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH14_RESTORATIONIST) == (choice == GRADO_VILLAGE_SELF ? 3 : 2));

        StartAvailableChestTileEvent(15, 2);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh14_ChestOceanSeal);
        GradoCh14_OpenChestOceanSeal();

        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh14_VisitVillage();
        GradoCh14_VisitVillage();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 800);

        GradoCh14_SelectPendingVillage(GRADO_VILLAGE_GARRISON);
        EXPECT(GradoCh14_ConfirmPendingVillage(FALSE) == FALSE);
        GradoCh14_SelectPendingVillage(choice);
        EXPECT(GradoCh14_ConfirmPendingVillage(TRUE) == TRUE);
        GradoCh14_ApplyVillageChoice(GRADO_VILLAGE_SELF); /* idempotent */

        GetUnitFromCharId(GRADO_CHAR_BOSS_CH14_VOSK)->state |= US_DEAD;
        GradoCh14_RecordClear();

        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, &val) == GRADO_STATE_VALUE_VALID && val == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH14_LUND_EXPOSED, GRADO_CHAPTER_CH14, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH14, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }
}

/* TEST-CH15-MAIN + TEST-CHOICE-DUAL: ALL 3x3=9 independent MED x DATA pairs + independent Natasha/Knoll at-event absence + later retirement immutability + SRAM! */
static void RunTestCh15DualChoice(void)
{
    u16 med, data, val = 0;

    /* 1. Exhaustive 3x3 = 9 independent combinations! */
    for (med = GRADO_RAUSTEN_MED_FULL; med <= GRADO_RAUSTEN_MED_REFUSE; med++)
    {
        for (data = GRADO_RAUSTEN_DATA_SURRENDER; data <= GRADO_RAUSTEN_DATA_RETAIN; data++)
        {
            u32 goldBefore;
            u32 expectedMedBonus = (med == GRADO_RAUSTEN_MED_FULL) ? 1500u : 0u;

            ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
            ResetTestSram();
            EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH15) == &gGradoCh15Events);
            GradoCh15_InitOpeningState();
            EXPECT(GetUnitFromCharId(GRADO_CHAR_LARACHEL) != NULL && GetUnitFromCharId(GRADO_CHAR_DOZLA) != NULL);

            StartAvailableChestTileEvent(14, 2);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh15_ChestPhysic);
            GradoCh15_OpenChestPhysic();

            goldBefore = gPlaySt.partyGoldAmount;
            GradoCh15_SelectPendingMed(GRADO_RAUSTEN_MED_REFUSE);
            EXPECT(GradoCh15_ConfirmPendingMed(FALSE) == FALSE);
            GradoCh15_SelectPendingMed(med);
            EXPECT(GradoCh15_ConfirmPendingMed(TRUE) == TRUE);
            EXPECT(gPlaySt.partyGoldAmount == goldBefore + expectedMedBonus);

            GradoCh15_SelectPendingData(GRADO_RAUSTEN_DATA_SURRENDER);
            EXPECT(GradoCh15_ConfirmPendingData(FALSE) == FALSE);
            GradoCh15_SelectPendingData(data);
            EXPECT(GradoCh15_ConfirmPendingData(TRUE) == TRUE);

            /* Shop open iff MED != REFUSE */
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_SHOP_OPEN, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID
                && val == (med == GRADO_RAUSTEN_MED_REFUSE ? 0 : 1));

            /* Later retirement of BOTH Natasha & Knoll MUST NOT rewrite either committed choice! */
            GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH15, 1);
            GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH15, 1);
            GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_LIMITED);
            GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_JOINT);
            GradoCh15_RecordClear();

            WriteGameSave(SAVE_ID_GAME0);
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            {
                struct GradoStateLoadDiagnostic diag;
                EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
                EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == med);
                EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == data);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            }
        }
    }

    /* 2. Independent at-event absence: Natasha retired ONLY -> MED substituted to LIMITED + NATASHA_ABSENT=1, while Knoll STILL chooses RETAIN cleanly! */
    ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH15, 1);
    GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_FULL);
    GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_RETAIN);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_LIMITED);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_RETAIN);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* 3. Independent at-event absence: Knoll retired ONLY -> DATA substituted to JOINT + KNOLL_ABSENT=1, while Natasha STILL chooses FULL cleanly! */
    ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH15, 1);
    GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_FULL);
    GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_RETAIN);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_FULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_JOINT);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
}

/* TEST-CH16-MAIN: Prior WYVERN/MED/DATA consequences, forecasted quake + non-lethal aftershock, Phantom City reveal, 3-squad evacuation, final Weiss defeat, Suspend + SRAM */
static void RunTestCh16SouthernFissure(void)
{
    u16 val = 0;
    u32 goldBefore;
    struct Unit * evac;
    struct Unit * amelia;

    ResetTestWorld(GRADO_CHAPTER_CH16, 0, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH16) == &gGradoCh16Events);
    GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH16, GRADO_WYVERN_SHIELD);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH16, GRADO_RAUSTEN_MED_FULL);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH16, GRADO_RAUSTEN_DATA_RETAIN);

    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh16_InitOpeningState();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500); /* STATE-WYVERN == SHIELD bonus */
    evac = GetUnitFromCharId(GRADO_CHAR_CH16_EVACUEE);
    EXPECT(evac != NULL && evac->maxHP == 26); /* STATE-RAUSTEN-MED == FULL */
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH16_FISSURE_FOE) == 3); /* DATA == RETAIN spawns extra Gorgon! */

    /* Forecasted quake -> aftershock deals non-lethal rockfall & reveals Phantom City */
    GradoCh16_ForecastQuake();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 9; amelia->yPos = 6; amelia->curHP = 3;
    GradoCh16_TriggerAftershock();
    EXPECT(amelia->curHP == 1); /* non-lethal floor */
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_CITY_REVEALED, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Armory (blue-only) + scripted vault chest */
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_WEISS);
    GradoCh16_ClaimArmory();
    EXPECT(gEventSlots[EVT_SLOT_C] == 0);
    gActiveUnit = amelia;
    GradoCh16_ClaimArmory();
    EXPECT(gEventSlots[EVT_SLOT_C] == 1);
    StartAvailableChestTileEvent(16, 10);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh16_ChestVault);
    GradoCh16_OpenChestVault();

    /* Evacuate 1 squad via west exit + verify core-axis defeat-talk gate works on CH-16! */
    gActiveUnit = evac;
    GradoCh16_CheckWestEscape();
    EXPECT(gEventSlots[EVT_SLOT_C] == 1);
    EXPECT(GradoCh16_CountEvacuated() == 3); /* 1 evacuated + 2 alive */
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_DUESSEL) == TRUE);
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_NATASHA) == TRUE);
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_KNOLL) == TRUE);
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_CORMAG) == TRUE);

    /* Final Weiss lethal defeat + SRAM persistence */
    GetUnitFromCharId(GRADO_CHAR_WEISS)->state |= US_DEAD;
    GradoCh16_RecordClear();
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_WEISS_DOWN, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_CITY_REVEALED, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 3);
    }
}

/* Chapter titles 0..17 (negative control 18 == FALSE) */
static void RunTestChapterTitles(void)
{
    u32 buf[64 * 8];
    u32 id;
    for (id = 0; id <= 17; id++)
        EXPECT(GradoChapterTitle_RenderToBuffer(buf, id) == TRUE);
    EXPECT(GradoChapterTitle_RenderToBuffer(buf, 18) == FALSE);
}

int main(void)
{
    RunTestCh13Wyverns();
    RunTestCh14Village();
    RunTestCh15DualChoice();
    RunTestCh16SouthernFissure();
    RunTestChapterTitles();
    printf("{\"status\":\"ok\",\"tests\":[\"TEST-CH13-MAIN\",\"TEST-CH14-MAIN\",\"TEST-CH15-MAIN\",\"TEST-CH16-MAIN\",\"TEST-CHOICE-DUAL\",\"TEST-CH-TITLES-0..17\"]}\n");
    return 0;
}
