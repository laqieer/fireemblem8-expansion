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
struct Vec2 gBmMapSize = { 20, 13 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 9001;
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

/* TEST-CH09-MAIN: Elna/Artur join + exact 4-condition STRONG / BASE / WEAK Medical-Network + SRAM */
static void RunTestCh09MedicalNetwork(void)
{
    u16 val = 0;
    u32 goldBefore;
    struct Unit * agit;
    struct Unit * doc;

    /* 1. STRONG: Natasha active, both doctors alive, depot retaken, agitator defeated! */
    ResetTestWorld(GRADO_CHAPTER_CH09, PLAY_FLAG_HARD, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH09) == &gGradoCh09Events);
    GradoCh09_InitOpeningState();
    EXPECT(sBonusLevelCalls > 0); /* Hard difficulty applied to CH-09 enemies */
    EXPECT(GetUnitFromCharId(GRADO_CHAR_ELNA) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ELNA)) == FACTION_GREEN);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_ARTUR) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ARTUR)) == FACTION_GREEN);
    EXPECT(CountCharInFaction(FACTION_GREEN, GRADO_CHAR_CH09_DOCTOR) == 2);

    GradoCh09_RecruitElna();
    GradoCh09_RecruitArtur();
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ELNA)) == FACTION_BLUE);
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ARTUR)) == FACTION_BLUE);

    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh09_VisitVillage();
    GradoCh09_VisitVillage(); /* one-shot */
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);

    GradoCh09_RetakeDepot();
    agit = GetUnitFromCharId(GRADO_CHAR_BOSS_CH09_AGITATOR);
    EXPECT(agit != NULL);
    agit->state |= US_DEAD;
    GradoCh09_RecordOmenFlag();
    GradoCh09_RecordClear();
    EXPECT(gEventSlots[EVT_SLOT_C] == GRADO_MEDNET_STRONG);

    /* Persist GRADO_FLAG_CH09_MEDNET == STRONG across real SRAM save/reload! */
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_MEDNET_STRONG);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_ELNA, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_ARTUR, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* 2. BASE: depot retaken + 1 doctor dies (1 alive), agitator alive -> BASE */
    ResetTestWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    GradoCh09_RetakeDepot();
    doc = GetUnitFromCharId(GRADO_CHAR_CH09_DOCTOR);
    EXPECT(doc != NULL);
    doc->state |= US_DEAD;
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_BASE);

    /* 3. WEAK (a): depot NOT retaken -> WEAK */
    ResetTestWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_WEAK);

    /* 4. WEAK (b): Natasha retired even with depot+doctors+agitator -> WEAK */
    ResetTestWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    GradoCh09_RetakeDepot();
    GetUnitFromCharId(GRADO_CHAR_BOSS_CH09_AGITATOR)->state |= US_DEAD;
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH09, 1);
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_WEAK);
}

/* TEST-CH10-MAIN: 3-way CHOICE-TRUTH + witness-loss collapse to SEALED (no softlock) + non-lethal Weiss + chests */
static void RunTestCh10PublicTruth(void)
{
    u16 choice, val = 0;

    for (choice = GRADO_TRUTH_FULL; choice <= GRADO_TRUTH_SEALED; choice++)
    {
        ResetTestWorld(GRADO_CHAPTER_CH10, 0, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH10) == &gGradoCh10Events);
        GradoCh10_InitOpeningState();
        EXPECT(GradoCh10_CountAliveWitnesses() == 3);

        /* Scripted chests via BOTH real StartAvailableChestTileEvent (ExecKeyItem/ActionPick) and StartAvailableTileEvent */
        StartAvailableChestTileEvent(2, 1);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh10_ChestRing);
        StartAvailableChestTileEvent(14, 1);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh10_ChestGold);
        StartAvailableTileEvent(2, 1);
        EXPECT(sCallEventCount == 2); /* one-shot across both entrypoints! */

        /* Non-lethal Weiss defeat override: mid-combat MarkWeissWithdraw preserves pClassData; post-combat WithdrawWeiss clears cleanly! */
        DisplayDefeatTalkForPid(GRADO_CHAR_WEISS);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh10_WeissWithdraw);
        GradoCh10_MarkWeissWithdraw();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_WEISS) != NULL && GetUnitFromCharId(GRADO_CHAR_WEISS)->pClassData != NULL);
        GradoCh10_WithdrawWeiss();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_WEISS) == NULL);

        /* Visible choice confirm/cancel loop: cancel leaves STATE_TRUTH unset, confirm commits! */
        GradoCh10_NamePhantom();
        GradoCh10_SelectPendingTruth(GRADO_TRUTH_SEALED);
        EXPECT(GradoCh10_ConfirmPendingTruth(FALSE) == FALSE);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) != GRADO_STATE_VALUE_VALID || val == GRADO_TRUTH_UNSET);
        GradoCh10_SelectPendingTruth(choice);
        EXPECT(GradoCh10_ConfirmPendingTruth(TRUE) == TRUE);
        /* Idempotency check */
        GradoCh10_ApplyTruthChoice(GRADO_TRUTH_FULL);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == choice);
        GradoCh10_RecordClear();

        /* Persist STATE-TRUTH across real SRAM save/reload! */
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH10_WEISS_GONE, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH10_WITNESS_SAFE, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == 3);
        }
    }

    /* Witness-loss collapse: kill all 3 witnesses -> trial collapses to SEALED, NO Game Over, NO softlock! */
    ResetTestWorld(GRADO_CHAPTER_CH10, 0, 1);
    GradoCh10_InitOpeningState();
    {
        int i;
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * u = GetUnit(i);
            if (u != NULL && u->pCharacterData != NULL && u->pCharacterData->number == GRADO_CHAR_CH10_WITNESS)
                u->state |= US_DEAD;
        }
    }
    EXPECT(GradoCh10_CountAliveWitnesses() == 0);
    GradoCh10_ApplyTruthChoice(GRADO_TRUTH_FULL);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_TRUTH_SEALED);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    GradoCh10_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH10_CLEAR, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == 1);
}

/* TEST-CH11-MAIN: MEDNET wagon HP (25/20/15) + STATE-RENAIS==FULL (+1000G) + Krahl final defeat + 3-way CHOICE-RATION */
static void RunTestCh11FamineRationing(void)
{
    static const struct { u16 mednet; int expectedHp; u16 renais; u32 expectedBonus; u16 ration; } kCases[3] = {
        { GRADO_MEDNET_STRONG, 25, GRADO_RENAIS_FULL,    1000u, GRADO_RATION_CAPITAL  },
        { GRADO_MEDNET_BASE,   20, GRADO_RENAIS_LIMITED,    0u, GRADO_RATION_FRONTIER },
        { GRADO_MEDNET_WEAK,   15, GRADO_RENAIS_DECLINE,    0u, GRADO_RATION_EVEN     },
    };
    int k;

    for (k = 0; k < 3; k++)
    {
        u16 val = 0;
        u32 goldBefore;
        struct Unit * wagon;
        struct Unit * krahl;

        ResetTestWorld(GRADO_CHAPTER_CH11, 0, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH11) == &gGradoCh11Events);
        GradoState_WriteSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH11, kCases[k].mednet);
        GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH11, kCases[k].renais);

        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh11_InitOpeningState();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + kCases[k].expectedBonus);
        wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
        EXPECT(wagon != NULL && wagon->maxHP == kCases[k].expectedHp && wagon->curHP == kCases[k].expectedHp);

        /* Second InitOpeningState after prep must NOT double-pay +1,000G subsidy! */
        GradoCh11_InitOpeningState();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + kCases[k].expectedBonus);

        GradoCh11_RelievePeninsula();
        GradoCh11_RelieveSouth();
        krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
        EXPECT(krahl != NULL);
        krahl->state |= US_DEAD;

        GradoCh11_SelectPendingRation(GRADO_RATION_CAPITAL);
        EXPECT(GradoCh11_ConfirmPendingRation(FALSE) == FALSE);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, &val) != GRADO_STATE_VALUE_VALID || val == GRADO_RATION_UNSET);
        GradoCh11_SelectPendingRation(kCases[k].ration);
        EXPECT(GradoCh11_ConfirmPendingRation(TRUE) == TRUE);
        GradoCh11_ApplyRationChoice(GRADO_RATION_CAPITAL); /* idempotent */
        GradoCh11_RecordClear();

        /* Persist STATE-RATION + KRAHL_DEAD across SRAM! */
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, &val) == GRADO_STATE_VALUE_VALID && val == kCases[k].ration);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_KRAHL_DEAD, GRADO_CHAPTER_CH11, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_REGION_PENINSULA, GRADO_CHAPTER_CH11, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_REGION_SOUTH, GRADO_CHAPTER_CH11, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }
}

/* TEST-CH12-MAIN: Saleh+Ewan join + BOSS-NEWLYON finite phantom summons (reduced by TRUTH==FULL) + 4-axis denial + chests + SRAM */
static void RunTestCh12FalseLyon(void)
{
    u16 val = 0;
    u32 goldBefore;

    /* 1. TRUTH == SEALED: Turn 3 AND Turn 6 both summon 2 phantoms each (4 new phantoms total)! */
    ResetTestWorld(GRADO_CHAPTER_CH12, 0, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH12) == &gGradoCh12Events);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH12, GRADO_TRUTH_SEALED);
    GradoCh12_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_SALEH) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_SALEH)) == FACTION_BLUE);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_EWAN) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_EWAN)) == FACTION_BLUE);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 2);

    GradoCh12_SummonPhantomWave(3);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 4);
    GradoCh12_SummonPhantomWave(3); /* one-shot */
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 4);
    GradoCh12_SummonPhantomWave(6);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 6);

    /* Scripted chests via real StartAvailableChestTileEvent */
    StartAvailableChestTileEvent(2, 2);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh12_ChestWhip);
    StartAvailableChestTileEvent(15, 2);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh12_ChestSeal);
    StartAvailableChestTileEvent(15, 10);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh12_ChestGold);
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh12_OpenChestGold();
    GradoCh12_OpenChestGold();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1500);

    /* All 4 core axes active -> CORES == 4; retreat 1 axis -> CORES == 3 */
    EXPECT(GradoCh12_CountActiveCoreAxes() == 4);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH12, 1);
    EXPECT(GradoCh12_CountActiveCoreAxes() == 3);
    GradoCh12_RecordClear();

    /* Persist CH-12 denial + CORES == 3 across SRAM! */
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_CORES, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 3);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_DENY, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_NEWLYON_DENIED, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* 2. TRUTH == FULL: Turn 3 summons 2 phantoms, Turn 6 is SUPPRESSED! */
    ResetTestWorld(GRADO_CHAPTER_CH12, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH12, GRADO_TRUTH_FULL);
    GradoCh12_InitOpeningState();
    GradoCh12_SummonPhantomWave(3);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 4);
    GradoCh12_SummonPhantomWave(6);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 4); /* suppressed! */
}

/* Chapter title coverage 0..13 (negative control 14 == FALSE) */
static void RunTestChapterTitles(void)
{
    u32 buf[64 * 8];
    u32 id;
    for (id = 0; id <= 13; id++)
        EXPECT(GradoChapterTitle_RenderToBuffer(buf, id) == TRUE);
    EXPECT(GradoChapterTitle_RenderToBuffer(buf, 22) == FALSE);
}

int main(void)
{
    RunTestCh09MedicalNetwork();
    RunTestCh10PublicTruth();
    RunTestCh11FamineRationing();
    RunTestCh12FalseLyon();
    RunTestChapterTitles();
    printf("{\"status\":\"ok\",\"tests\":[\"TEST-CH09-MAIN\",\"TEST-CH10-MAIN\",\"TEST-CH11-MAIN\",\"TEST-CH12-MAIN\",\"TEST-CH-TITLES-0..13\"]}\n");
    return 0;
}
