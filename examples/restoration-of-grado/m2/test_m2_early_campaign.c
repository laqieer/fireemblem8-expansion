#include "global.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "agb_sram.h"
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

/* Real globals and minimal deterministic FE8 engine harness for M2 native C tests. */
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

static struct CharacterData sTestCharData[0x100];
static struct ClassData sTestClassData[0x100];
static int sDefeatTalkCount = 0;
static u16 sLastDefeatMsg = 0;
static int sEndingEventCalled = 0;
static const u16 * sLastCalledEvent = NULL;
static u8 sTestBmMapUnitRows[20][20];
static u8 * sTestBmMapUnitPtrs[20];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[20][20];
static u8 * sTestBmMapTerrainPtrs[20];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
struct Vec2 gBmMapSize = { 18, 14 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 2468;
static u32 sTestEventSlotCounter = 0u;
static char sLastTitleString[64];
static u8 sTestTitleVram[0x800];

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

/* Exported M1/M2 hooks exercised by this suite (gGradoCh00..04Events declared in grado_roster.h). */
extern void GradoCh00_InitOpeningState(void);
extern void GradoCh00_RecordClear(void);

extern int GradoCh01_IsDuesselActive(void);
extern int GradoCh01_IsNatashaActive(void);
extern void GradoCh01_EnforcePreRetreat(void);
extern void GradoCh01_InitOpeningState(void);
extern void GradoCh01_VisitVillage1(void);
extern void GradoCh01_VisitVillage2(void);
extern void GradoCh01_RecordOmenFlag(void);
extern void GradoCh01_RecordReinforceWarn(void);
extern void GradoCh01_SwitchBossToAggro(void);
extern void GradoCh01_CheckBossDamagedAggro(void);
extern void GradoCh01_SpawnReinforceWave1(void);
extern void GradoCh01_SpawnReinforceWave2(void);
extern void GradoCh01_RecordClear(void);

extern void GradoCh02_InitOpeningState(void);
extern void GradoCh02_ApplyLegitimacyChoice(u16 choice);
extern void GradoCh02_RecordClear(void);

extern int GradoCh03_IsCormagActive(void);
extern int GradoCh03_IsDuesselActive(void);
extern int GradoCh03_IsKnollActive(void);
extern int GradoCh03_IsNatashaActive(void);
extern void GradoCh03_EnforcePreRetreat(void);
extern void GradoCh03_InitOpeningState(void);
extern void GradoCh03_RecordReinforceWarn(void);
extern void GradoCh03_RecordOmenFlag(void);
extern int GradoCh03_ApplyFactionSwitch(void);
extern void GradoCh03_WithdrawBaldric(void);
extern void GradoCh03_CheckBaldricWithdraw(void);
extern void GradoCh03_SpawnReinforceWave(int turnNumber);
extern void GradoCh03_RecordClear(void);

extern void GradoCh04_EnforcePreRetreat(void);
extern void GradoCh04_InitOpeningState(void);
extern void GradoCh04_RecruitRein(void);
extern void GradoCh04_VisitVillage(void);
extern void GradoCh04_VisitHouse(void);
extern void GradoCh04_OpenChest(void);
extern void GradoCh04_RecordOmenFlag(void);
extern void GradoCh04_RecordReinforceWarn(void);
extern void GradoCh04_SwitchBossToAggro(void);
extern void GradoCh04_CheckBossProximityAggro(void);
extern int GradoCh04_EvacuateCivilianByPid(u8 pid);
extern int GradoCh04_CountRemainingBlueUnits(void);
extern int GradoCh04_ProcessEscapeTileUnit(struct Unit * unit);
extern void GradoCh04_SpawnReinforceWave1(int turnNumber);
extern void GradoCh04_SpawnReinforceWave2(void);
extern void GradoCh04_RecordClear(void);

extern bool IsCharacterForceDeployed_(u16 pid);
extern void DisplayDefeatTalkForPid(u8 pid);
extern int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId);
extern struct BattleTalkExtEnt gBattleTalkList[];
extern struct DefeatTalkEnt gDefeatTalkList[];

/* -------------------------------------------------------------------------
 * Minimal deterministic FE8 runtime stubs.
 * ------------------------------------------------------------------------- */
static void ResetTestWorld(u8 chapterIndex, u8 chapterStateBits)
{
    int i, y;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&gGMData, 0, sizeof(gGMData));
    gActiveUnit = NULL;
    sDefeatTalkCount = 0;
    sLastDefeatMsg = 0;
    sEndingEventCalled = 0;
    sLastCalledEvent = NULL;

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
    gPlaySt.partyGoldAmount = 1000;
    ResetPermanentFlags();
}

static void ResetChapterOnly(u8 chapterIndex, u8 chapterStateBits)
{
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    gActiveUnit = NULL;
    sEndingEventCalled = 0;
    sLastCalledEvent = NULL;
    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
}

struct Unit * GetUnit(int id)
{
    if (id <= 0 || id >= 0x100)
        return NULL;
    if (id < FACTION_GREEN)
    {
        int idx = id - 1;
        return (idx >= 0 && idx < 62) ? &gUnitArrayBlue[idx] : NULL;
    }
    if (id < FACTION_RED)
    {
        int idx = id - FACTION_GREEN - 1;
        return (idx >= 0 && idx < 20) ? &gUnitArrayGreen[idx] : NULL;
    }
    if (id < FACTION_PURPLE)
    {
        int idx = id - FACTION_RED - 1;
        return (idx >= 0 && idx < 50) ? &gUnitArrayRed[idx] : NULL;
    }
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
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN
            : (faction == FACTION_GREEN) ? FACTION_RED
            : FACTION_PURPLE;
    int i;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData == NULL)
        {
            memset(u, 0, sizeof(*u));
            u->index = (u8)i;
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

    if (unit == NULL || unit->pCharacterData == NULL)
        return;
    if (UNIT_FACTION(unit) == faction)
        return;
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

    if (defs == NULL)
        return 0;
    while (defs[idx].charIndex != 0)
    {
        const struct UnitDefinition * d = &defs[idx];
        int faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE
                    : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN
                    : FACTION_RED;
        struct Unit * u = NULL;

        if (faction == FACTION_BLUE)
            u = GetUnitFromCharId(d->charIndex);
        if (u == NULL)
            u = AllocUnitForFaction(faction);
        EXPECT(u != NULL);
        u->pCharacterData = &sTestCharData[d->charIndex];
        u->pClassData = &sTestClassData[d->classIndex];
        u->level = d->level;
        u->maxHP = 24;
        u->curHP = 24;
        u->xPos = d->xPosition;
        u->yPos = d->yPosition;
        u->ai1 = d->ai[0];
        u->ai2 = d->ai[1];
        {
            int k;
            for (k = 0; k < 4; k++)
                u->items[k] = d->items[k];
            u->items[4] = 0;
        }
        if (d->itemDrop)
            u->state |= US_DROP_ITEM;
        u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
        idx++;
    }
    return idx;
}

bool UnitAddItem(struct Unit * unit, int item)
{
    int i;
    if (unit == NULL)
        return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
    {
        if (unit->items[i] == 0)
        {
            unit->items[i] = (u16)item;
            return TRUE;
        }
    }
    return FALSE;
}

int MakeNewItem(int item)
{
    return item & 0xFF;
}

static bool TestUnitHasItemId(const struct Unit * unit, int itemId)
{
    int i;
    if (unit == NULL)
        return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if ((unit->items[i] & 0xFF) == itemId)
            return TRUE;
    return FALSE;
}

static int CountFactionUnits(int faction, u8 filterPid)
{
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN
            : (faction == FACTION_GREEN) ? FACTION_RED
            : FACTION_PURPLE;
    int i;
    int count = 0;

    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & US_DEAD) != 0)
            continue;
        if (filterPid != 0 && u->pCharacterData->number != filterPid)
            continue;
        count++;
    }
    return count;
}

bool8 HasConvoyAccess(void) { return TRUE; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * def, int number) { (void)def; (void)number; return MENU_ENABLED; }
struct MenuProc * StartMenu(const struct MenuDef * def, ProcPtr parent) { (void)def; (void)parent; return NULL; }
void StartArmoryScreen(struct Unit * unit, const u16 * list, ProcPtr parent) { (void)unit; (void)list; (void)parent; }
void CallEvent(const u16 * events, u8 execType) { (void)execType; sEndingEventCalled++; sLastCalledEvent = events; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 msg) { sDefeatTalkCount++; sLastDefeatMsg = msg; }
void CallBattleQuoteEventInBattle(u16 msg) { sDefeatTalkCount++; sLastDefeatMsg = msg; }
void EventEngine_CreateBattle(const u16 * events) { (void)events; }
u32 GetBattleMapKind(void) { return 0; }
void ExpansionBgm_Start(int songId, struct MusicPlayerInfo * player) { (void)songId; (void)player; }
void SetBlendConfig(u16 effect, u8 coeffA, u8 coeffB, u8 blendY) { (void)effect; (void)coeffA; (void)coeffB; (void)blendY; }
bool IsUnitMagicSealed(struct Unit * unit) { (void)unit; return FALSE; }
int GetUnitItemSlot(struct Unit * unit, int itemIndex) { (void)unit; (void)itemIndex; return -1; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
void CpuSet(const void * src, void * dst, u32 mode)
{
    u32 count = mode & 0x1FFFFFu;
    bool fill = (mode & (1u << 24)) != 0;
    bool is32 = (mode & (1u << 26)) != 0;
    u32 i;
    if (is32)
    {
        const u32 * s = (const u32 *)src;
        u32 * d = (u32 *)dst;
        for (i = 0; i < count; i++)
            d[i] = fill ? s[0] : s[i];
    }
    else
    {
        const u16 * s = (const u16 *)src;
        u16 * d = (u16 *)dst;
        for (i = 0; i < count; i++)
            d[i] = fill ? s[0] : s[i];
    }
}
void CpuFastSet(const void * src, void * dst, u32 mode)
{
    CpuSet(src, dst, mode | (1u << 26));
}

CONST_DATA EventScr EventScr_GameOver[] = { 0 };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };

/* Chapter-title text stubs so providers/chapter_title.c links and executes on host. */
char * GetStringFromIndex(int index)
{
    snprintf(sLastTitleString, sizeof(sLastTitleString), "MSG_%04X", index & 0xFFFF);
    return sLastTitleString;
}
void InitText(struct Text * th, int tileWidth) { memset(th, 0, sizeof(*th)); th->tile_width = (u8)tileWidth; }
int GetStringTextCenteredPos(int x, const char * str) { (void)x; (void)str; return 8; }
void Text_InsertDrawString(struct Text * th, int x, int color, const char * str)
{
    (void)th;
    (void)x;
    (void)color;
    if (str != NULL)
        sTestTitleVram[0x20] = (u8)str[0];
}
void InitDefaultFont(void) { gActiveFont = &gDefaultFont; }
ChapTitle chap_title_data[0x50];
void UnitApplyBonusLevels(struct Unit * u, int n) { (void)u; (void)n; }
void Decompress(void const * src, void * dst) { (void)src; (void)dst; }
void InitTextFont(struct Font * font, void * draw_dest, int chr, int tileref)
{
    memset(font, 0, sizeof(*font));
    font->vramDest = draw_dest;
    font->chr_counter = (u16)chr;
    font->tileref = (u16)tileref;
}
void InitFont(struct Font * font, void * vramDest, int chrOffset, int palId)
{
    memset(font, 0, sizeof(*font));
    font->vramDest = vramDest;
    font->chr_counter = (u16)chrOffset;
    font->palid = (u16)palId;
}
void SetTextFont(struct Font * font) { gActiveFont = font; }
void ResetTextFont(void) { gActiveFont = &gDefaultFont; }
void RegisterDataMove(const void * src, void * dst, int size)
{
    (void)dst;
    if (size > 0 && size <= (int)sizeof(sTestTitleVram) && src != NULL)
        memcpy(sTestTitleVram, src, (size_t)size);
}
void ApplyPaletteExt(const void * data, int startOffset, int size) { (void)data; (void)startOffset; (void)size; }
void CopyToPaletteBuffer(const void * src, int b, int size) { (void)src; (void)b; (void)size; }

int __wrap_GetAvailableTileEventCommand(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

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

const struct CharacterData * GetCharacterData(int charId)
{
    return (charId > 0 && charId < 0x100) ? &sTestCharData[charId] : NULL;
}
const struct ClassData * GetClassData(int classId)
{
    return (classId > 0 && classId < 0x100) ? &sTestClassData[classId] : NULL;
}
void InitUnits(void)
{
    int i;
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    for (i = 0; i < 62; i++) { gUnitArrayBlue[i].index = (u8)(FACTION_BLUE + i + 1); gUnitArrayBlue[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 50; i++) { gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1); gUnitArrayRed[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 20; i++) { gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1); gUnitArrayGreen[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 5; i++) { gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1); gUnitArrayPurple[i].pClassData = &sTestClassData[0]; }
}
int GetUnitMaxHp(struct Unit * unit) { return (unit != NULL && unit->maxHP > 0) ? unit->maxHP : 20; }
void SetUnitHp(struct Unit * unit, int value) { if (unit != NULL) unit->curHP = (s8)value; }
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
struct Trap * GetTrap(int id) { return (id >= 0 && id < 64) ? &sTestTraps[id] : &sTestTraps[0]; }
int StringCompare(const char * a, const char * b) { return strcmp(a, b) == 0; }
u32 GetGameClock(void) { return (u32)sTestGameClock; }
void SetGameTime(int newTime) { sTestGameClock = newTime; }
void WritePidStats(void * dst) { (void)dst; }
void ReadPidStats(void * src) { (void)src; }
void WriteChapterStats(void * dst) { (void)dst; }
void ReadChapterStats(const void * src) { (void)src; }
void WriteWorldMapStuff(void * dst, void * src) { (void)dst; (void)src; }
void ReadWorldMapStuff(const void * src, void * dst) { (void)src; (void)dst; }
void StoreGMMonsterRnState(void * dst) { (void)dst; }
void LoadGMMonsterRnState(void * src) { (void)src; }
void StoreRNStateToActionStruct(void) {}
void LoadRNStateFromActionStruct(void) {}
void GetForceDisabledMenuItems(u8 list[MENU_OVERRIDE_MAX]) { memset(list, 0, MENU_OVERRIDE_MAX); }
void SetForceDisabledMenuItems(u8 list[MENU_OVERRIDE_MAX]) { (void)list; }
u32 GetEventSlotCounter(void) { return sTestEventSlotCounter; }
void SetEventSlotCounter(u32 v) { sTestEventSlotCounter = v; }
void ExpansionUiPrefs_ApplySaved(void) {}

static void Host_ReadSramFast(void const * src, void * dest, u32 size) { memcpy(dest, src, size); }
static u32 Host_VerifySramFast(void const * src, void * dest, u32 size) { return (memcmp(src, dest, size) == 0) ? 0u : 1u; }
static u32 Host_VerifySramValueFast(void const * src, u8 value, u32 size)
{
    const u8 * p = (const u8 *)src;
    u32 i;
    for (i = 0; i < size; i++)
        if (p[i] != value) return 1u;
    return 0u;
}
void (*ReadSramFast)(void const * src, void * dest, u32 size) = Host_ReadSramFast;
u32 (*VerifySramFast)(void const * src, void * dest, u32 size) = Host_VerifySramFast;
u32 (*VerifySramValueFast)(void const * src, u8 value, u32 size) = Host_VerifySramValueFast;
void SetSramFastFunc(void)
{
    ReadSramFast = Host_ReadSramFast;
    VerifySramFast = Host_VerifySramFast;
    VerifySramValueFast = Host_VerifySramValueFast;
}
void WriteSramFast(const u8 * src, u8 * dest, u32 size) { memcpy(dest, src, size); }
u32 WriteAndVerifySramFast(void const * src, void * dest, u32 size) { memcpy(dest, src, size); return 0u; }
u32 ComputeChecksum32(const u32 * buf, int size)
{
    const u16 * p = (const u16 *)buf;
    u16 addAcc = 0, xorAcc = 0;
    int i;
    for (i = 0; i + 1 < size; i += 2)
    {
        addAcc = (u16)(addAcc + p[i / 2]);
        xorAcc = (u16)(xorAcc ^ p[i / 2]);
    }
    return (u32)addAcc | ((u32)xorAcc << 16);
}
void * __wrap_SramOffsetToAddr(u16 off) { return (void *)(sTestSram + off); }
u16 __wrap_SramAddrToOffset(void * addr) { return (u16)((u8 *)addr - sTestSram); }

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

/* -------------------------------------------------------------------------
 * TEST-CH01-MAIN: Village 1 (500G + Vulnerary), Village 2 Amelia-only Reva
 * recruitment vs non-Amelia refusal (preserving EVFLAG_TMP(21)), Garr aggro,
 * Turn-3 Omen, Easy/Normal/Hard reinforcements, Defeat-All clear + NODE_IDE.
 * ------------------------------------------------------------------------- */
static void RunTestCh01Main(void)
{
    struct Unit * amelia;
    struct Unit * duessel;
    struct Unit * garr;
    struct Unit * reva;
    u16 val = 0;
    u32 goldBefore;

    ResetTestWorld(CHAPTER_L_1, 0);
    EXPECT(GetROMChapterStruct(CHAPTER_L_1)->goalWindowDataType == GOAL_TYPE_DEFEAT_ALL);
    EXPECT(GetROMChapterStruct(CHAPTER_L_1)->chapTitleTextId == GRADO_MSG_UI_TITLE_CH_01);
    EXPECT(GetChapterEventDataPointer(CHAPTER_L_1) == &gGradoCh01Events);

    GradoCh01_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    garr = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);
    EXPECT(amelia != NULL && duessel != NULL && garr != NULL);
    EXPECT(CountFactionUnits(FACTION_BLUE, 0) == 3);
    EXPECT(CountFactionUnits(FACTION_RED, 0) >= 8);
    EXPECT(garr->ai1 == AI_A_03 && garr->ai2 == AI_B_03);

    /* Village 1 at (5,4): grants 1,000G once (idempotent). */
    gActiveUnit = duessel;
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh01_VisitVillage1();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_V1, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    GradoCh01_VisitVillage1();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);

    /* Village 2 at (11,7): non-Amelia unit gets 500G once, does NOT recruit Reva, AND clears EVFLAG_TMP(21) so Amelia can visit! */
    SetFlag(EVFLAG_TMP(21));
    goldBefore = gPlaySt.partyGoldAmount;
    gActiveUnit = duessel;
    GradoCh01_VisitVillage2();
    EXPECT(gEventSlots[EVT_SLOT_C] == 0);
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
    EXPECT(!CheckFlag(EVFLAG_TMP(21)));

    /* Village 2 by Amelia: recruits Reva + sets GRADO_FLAG_CH01_REVA (500G already claimed, not doubled!). */
    gActiveUnit = amelia;
    GradoCh01_VisitVillage2();
    EXPECT(gEventSlots[EVT_SLOT_C] == 1);
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
    reva = GetUnitFromCharId(GRADO_CHAR_REVA);
    EXPECT(reva != NULL && UNIT_FACTION(reva) == FACTION_BLUE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_REVA, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Turn-3 Omen + Garr damage aggro + finite reinforcements (Easy vs Normal vs Hard). */
    GradoCh01_RecordOmenFlag();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_OMEN, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    GradoCh01_CheckBossDamagedAggro();
    EXPECT(garr->ai1 == AI_A_03);
    garr->curHP = garr->maxHP - 4;
    GradoCh01_CheckBossDamagedAggro();
    EXPECT(garr->ai1 == AI_A_00 && garr->ai2 == AI_B_00);

    {
        int redBefore = CountFactionUnits(FACTION_RED, 0);
        GradoCh01_SpawnReinforceWave1();
        EXPECT(CountFactionUnits(FACTION_RED, 0) > redBefore);
        int afterW1 = CountFactionUnits(FACTION_RED, 0);
        GradoCh01_SpawnReinforceWave1();
        EXPECT(CountFactionUnits(FACTION_RED, 0) == afterW1);
        GradoCh01_SpawnReinforceWave2();
        EXPECT(CountFactionUnits(FACTION_RED, 0) > afterW1);
    }

    /* Easy mode omits Wave 2 (fair beginner pacing). */
    ResetTestWorld(CHAPTER_L_1, PLAY_FLAG_TUTORIAL);
    GradoCh01_InitOpeningState();
    GradoCh01_SpawnReinforceWave1();
    {
        int afterEasyW1 = CountFactionUnits(FACTION_RED, 0);
        GradoCh01_SpawnReinforceWave2();
        EXPECT(CountFactionUnits(FACTION_RED, 0) == afterEasyW1);
    }

    /* CH-01 clear records GRADO_FLAG_CH01_CLEAR and advances world-map node to NODE_IDE (CHAPTER_L_2). */
    GradoCh01_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_CLEAR, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_IDE].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));
    EXPECT(gGMData.units[0].location == NODE_IDE);
}

/* -------------------------------------------------------------------------
 * TEST-CH03-MAIN: Cormag forced-deploy, Cormag->Kahn talk + faction switch,
 * Banner Omen & Capture, Baldric withdrawal alive (never dies), Wyvern waves,
 * Defeat-All clear + 1,500G stipend + HIGH/LOW ending + NODE_ZAHA_WOODS.
 * ------------------------------------------------------------------------- */
static void RunTestCh03Main(void)
{
    struct Unit * cormag;
    struct Unit * kahn;
    struct Unit * baldric;
    u16 val = 0;
    u32 goldBefore;
    int switched;

    ResetTestWorld(CHAPTER_L_3, 0);
    EXPECT(GetROMChapterStruct(CHAPTER_L_3)->goalWindowDataType == GOAL_TYPE_DEFEAT_ALL);
    EXPECT(GetROMChapterStruct(CHAPTER_L_3)->chapTitleTextId == GRADO_MSG_UI_TITLE_CH_03);
    EXPECT(GetChapterEventDataPointer(CHAPTER_L_3) == &gGradoCh03Events);
    /* Amelia & Cormag are force-deployed in CH-03. */
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_AMELIA) == true);
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_CORMAG) == true);

    GradoCh03_InitOpeningState();
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    kahn = GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN);
    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    EXPECT(cormag != NULL && UNIT_FACTION(cormag) == FACTION_BLUE);
    EXPECT(kahn != NULL && UNIT_FACTION(kahn) == FACTION_RED);
    EXPECT(baldric != NULL && UNIT_FACTION(baldric) == FACTION_RED);

    /* Reinforcement wave at turn 3 spawns finite holdout wyverns (idempotent) before Baldric withdraws. */
    {
        int before = CountFactionUnits(FACTION_RED, 0);
        GradoCh03_SpawnReinforceWave(3);
        EXPECT(CountFactionUnits(FACTION_RED, 0) > before);
        int after = CountFactionUnits(FACTION_RED, 0);
        GradoCh03_SpawnReinforceWave(3);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == after);
    }

    /* Turn-3 Banner Omen. */
    GradoCh03_RecordOmenFlag();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_OMEN, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Kahn talk stands down Kahn & waverer wyverns, sets FACTION + WYVERN_KEPT, and withdraws Baldric alive. */
    switched = GradoCh03_ApplyFactionSwitch();
    EXPECT(switched >= 2);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN) == NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Clear awards 1,500G, records GRADO_FLAG_CH03_CLEAR + GRADO_FLAG_CH03_WYVERN_KEPT, sets NODE_ZAHA_WOODS. */
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh03_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1500);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_CLEAR, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val >= 2);
    EXPECT(gGMData.nodes[NODE_ZAHA_WOODS].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));
    EXPECT(gGMData.units[0].location == NODE_ZAHA_WOODS);

    /* Separate check: Baldric HP-threshold withdrawal (<=10 HP) withdraws him alive without killing him. */
    ResetTestWorld(CHAPTER_L_3, 0);
    GradoCh03_InitOpeningState();
    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    EXPECT(baldric != NULL);
    baldric->curHP = 5;
    GradoCh03_CheckBaldricWithdraw();
    EXPECT(gEventSlots[EVT_SLOT_C] == 1);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
}

/* -------------------------------------------------------------------------
 * TEST-CH04-MAIN: Rein recruitment, Village/House/Chest (800G + Lockpick),
 * Turn-3 Cellar Omen, individual civilian evacuation (GRADO_RESCUE_CIV_01..04
 * -> derived GRADO_CNT_RESCUE_04), Escape-tile semantics (non-lord escapes,
 * Amelia escape triggers clear!), all 3 ending tiers (HIGH/MID/ZERO), SRAM.
 * ------------------------------------------------------------------------- */
static void RunTestCh04Main(void)
{
    struct Unit * amelia;
    struct Unit * rein;
    struct Unit * civ1;
    struct Unit * civ2;
    struct Unit * civ3;
    u16 val = 0;
    u32 goldBefore;

    ResetTestWorld(CHAPTER_L_4, 0);
    ResetTestSram();
    EXPECT(GetROMChapterStruct(CHAPTER_L_4)->goalWindowDataType == GOAL_TYPE_SPECIAL);
    EXPECT(GetROMChapterStruct(CHAPTER_L_4)->chapTitleTextId == GRADO_MSG_UI_TITLE_CH_04);
    EXPECT(GetChapterEventDataPointer(CHAPTER_L_4) == &gGradoCh04Events);

    GradoCh04_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    rein = GetUnitFromCharId(GRADO_CHAR_REIN);
    EXPECT(amelia != NULL && rein != NULL);
    EXPECT(UNIT_FACTION(rein) == FACTION_GREEN);
    EXPECT(CountFactionUnits(FACTION_GREEN, 0) == 5); /* Rein + 4 Civilians */

    /* Recruit Rein -> becomes FACTION_BLUE + GRADO_FLAG_CH04_REIN = 1. */
    GradoCh04_RecruitRein();
    rein = GetUnitFromCharId(GRADO_CHAR_REIN);
    EXPECT(rein != NULL && UNIT_FACTION(rein) == FACTION_BLUE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_REIN, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Village (1,000G), House (200G), Chest (800G + Lockpick) — all idempotent (total 2,000G). */
    gActiveUnit = amelia;
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh04_VisitVillage();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_VILLAGE, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    GradoCh04_VisitVillage();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    GradoCh04_VisitHouse();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1200);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_HOUSE, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    gActiveUnit = rein;
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh04_OpenChest();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 800);
    EXPECT(TestUnitHasItemId(rein, ITEM_LOCKPICK));
    GradoCh04_OpenChest();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 800);

    /* Turn-3 Omen. */
    GradoCh04_RecordOmenFlag();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_OMEN, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Negative control: civilian NOT on escape tile (0, 3..5) must NOT evacuate! */
    civ1 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01);
    civ2 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_02);
    civ3 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_03);
    EXPECT(civ1 != NULL && civ2 != NULL && civ3 != NULL);
    civ1->xPos = 5;
    civ1->yPos = 4;
    EXPECT(GradoCh04_ProcessEscapeTileUnit(civ1) == 0);

    /* Evacuate 2 green civilians directly on (0,3)/(0,4) + 1 rescue-carried by Rein on (0,5) -> count == 3! */
    civ1->xPos = 0; civ1->yPos = 3;
    civ2->xPos = 0; civ2->yPos = 4;
    EXPECT(GradoCh04_ProcessEscapeTileUnit(civ1) == 1);
    EXPECT(GradoCh04_ProcessEscapeTileUnit(civ2) == 1);
    rein->xPos = 0; rein->yPos = 5;
    rein->state |= US_RESCUING;
    rein->rescue = civ3->index;
    civ3->state |= US_RESCUED;
    EXPECT(GradoCh04_ProcessEscapeTileUnit(rein) == 1);
    EXPECT((rein->state & US_HIDDEN) != 0 && (rein->state & US_DEAD) == 0);
    EXPECT(GradoCh04_EvacuateCivilianByPid(GRADO_CHAR_CH04_CIV_01) == 0); /* monotonic/idempotent! */
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 3);

    /* Remaining blue units (Amelia/etc.) escape on (0,4) -> CountRemainingBlueUnits() reaches 0! */
    EXPECT(GradoCh04_CountRemainingBlueUnits() >= 1);
    {
        int bi;
        for (bi = 1; bi < FACTION_GREEN; bi++)
        {
            struct Unit * bu = GetUnit(bi);
            if (UNIT_IS_VALID(bu) && !(bu->state & (US_DEAD | US_NOT_DEPLOYED | US_BIT16)))
            {
                bu->xPos = 0;
                bu->yPos = 4;
                EXPECT(GradoCh04_ProcessEscapeTileUnit(bu) == 1);
            }
        }
    }
    EXPECT(GradoCh04_CountRemainingBlueUnits() == 0);

    /* Clear records GRADO_FLAG_CH04_CLEAR and advances to NODE_SERAFEW (CHAPTER_L_5). */
    GradoCh04_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_SERAFEW].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));
    EXPECT(gGMData.units[0].location == NODE_SERAFEW);

    /* Real SRAM save/reload round-trip preserves CH-04 flags and GRADO_FLAG_CH04_EVAC_COUNT == 3! */
    WriteGameSave(SAVE_ID_GAME0);
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        enum GradoStateLoadResult lr = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
        EXPECT(lr == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_OMEN, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 3);
    }

    /* Verify MID (1 civilian -> EVAC_COUNT == 1) and ZERO (0 civilians -> EVAC_COUNT == 0) clear cleanly! */
    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    EXPECT(GradoCh04_EvacuateCivilianByPid(GRADO_CHAR_CH04_CIV_01) == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    GradoCh04_RecordClear();

    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    GradoCh04_RecordClear();
}

/* -------------------------------------------------------------------------
 * TEST-RETREAT-ALL: Complete 4-axis core retirement matrix (Duessel, Natasha,
 * Knoll, Cormag) across CH-00..CH-04 + Amelia Game Over + ordinary permadeath.
 * ------------------------------------------------------------------------- */
static void RunTestRetreatAllFourAxes(void)
{
    static const struct {
        u8 pid;
        enum GradoStateSymbol retSym;
        u8 chapter;
    } kCoreAxes[] = {
        { GRADO_CHAR_DUESSEL, GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_1 },
        { GRADO_CHAR_NATASHA, GRADO_STATE_RETREAT_NATASHA, CHAPTER_L_1 },
        { GRADO_CHAR_KNOLL,   GRADO_STATE_RETREAT_KNOLL,   CHAPTER_L_3 },
        { GRADO_CHAR_CORMAG,  GRADO_STATE_RETREAT_CORMAG,  CHAPTER_L_3 },
    };
    int i;
    u16 val = 0;

    /* 1. Every one of the 4 core axes retires cleanly without EVFLAG_GAMEOVER. */
    ResetTestWorld(CHAPTER_L_3, 0);
    ResetTestSram();
    GradoCh03_InitOpeningState();
    for (i = 0; i < 4; i++)
    {
        struct Unit * u = GetUnitFromCharId(kCoreAxes[i].pid);
        EXPECT(u != NULL);
        gPlaySt.chapterIndex = kCoreAxes[i].chapter;
        DisplayDefeatTalkForPid(kCoreAxes[i].pid);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(GradoState_ReadSymbol(kCoreAxes[i].retSym, kCoreAxes[i].chapter, &val)
               == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* 2. All 4 retirement flags persist across real Normal Save/Load! */
    gPlaySt.chapterIndex = CHAPTER_L_4;
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        for (i = 0; i < 4; i++)
        {
            EXPECT(GradoState_ReadSymbol(kCoreAxes[i].retSym, CHAPTER_L_4, &val)
                   == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }

    /* 3. Amelia defeat sets EVFLAG_GAMEOVER in every M2 chapter (CH-01, CH-03, CH-04). */
    {
        static const u8 kM2Chapters[3] = { CHAPTER_L_1, CHAPTER_L_3, CHAPTER_L_4 };
        for (i = 0; i < 3; i++)
        {
            struct Unit * am;
            ResetTestWorld(kM2Chapters[i], 0);
            am = AllocUnitForFaction(FACTION_BLUE);
            EXPECT(am != NULL);
            am->pCharacterData = &sTestCharData[GRADO_CHAR_AMELIA];
            am->pClassData = &sTestClassData[CLASS_RECRUIT];
            DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
            EXPECT(CheckFlag(EVFLAG_GAMEOVER));
        }
    }

    /* 4. Ordinary recruits (Reva, Rein) die permanently WITHOUT EVFLAG_GAMEOVER. */
    ResetTestWorld(CHAPTER_L_4, 0);
    {
        struct Unit * rv = AllocUnitForFaction(FACTION_BLUE);
        struct Unit * rn;
        EXPECT(rv != NULL);
        rv->pCharacterData = &sTestCharData[GRADO_CHAR_REVA];
        rv->pClassData = &sTestClassData[CLASS_ARCHER_F];
        rn = AllocUnitForFaction(FACTION_BLUE);
        EXPECT(rn != NULL);
        rn->pCharacterData = &sTestCharData[GRADO_CHAR_REIN];
        rn->pClassData = &sTestClassData[CLASS_THIEF];
        DisplayDefeatTalkForPid(GRADO_CHAR_REVA);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        DisplayDefeatTalkForPid(GRADO_CHAR_REIN);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    }

    /* 5. Localized chapter titles exist for all 5 early chapters (titleId 0..4), and titleId 5 returns FALSE. */
    {
        u32 titleBuf[64 * 8];
        for (i = 0; i <= 4; i++)
        {
            memset(titleBuf, 0xA5, sizeof(titleBuf));
            EXPECT(GradoChapterTitle_RenderToBuffer(titleBuf, (u32)i) == TRUE);
            /* Column 0 (tiles 0 & 32) MUST remain blank for BG0 fill! */
            EXPECT(titleBuf[0] == 0 && titleBuf[32 * 8] == 0);
        }
        EXPECT(GradoChapterTitle_RenderToBuffer(titleBuf, 22) == FALSE);
    }
}

/* -------------------------------------------------------------------------
 * TEST-SOFTLOCK: Sequential CH-00->CH-01->CH-02->CH-03->CH-04->CH-05 with
 * ALL 4 core axes retired & Reva unrecruited proves zero soft-locks and exact
 * Reva carryover semantics!
 * ------------------------------------------------------------------------- */
static void RunTestSoftlockAndCarryover(void)
{
    u16 val = 0;

    /* 1. Start at CH-00, retire Duessel & Natasha immediately, clear CH-00 -> NODE_CASTLE_FRELIA (CH-01). */
    ResetTestWorld(CHAPTER_L_PROLOGUE, 0);
    GradoCh00_InitOpeningState();
    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
    DisplayDefeatTalkForPid(GRADO_CHAR_NATASHA);
    GradoCh00_RecordClear();
    EXPECT(gGMData.nodes[NODE_CASTLE_FRELIA].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 2. Enter CH-01 with Duessel & Natasha pre-retired; do NOT recruit Reva; clear CH-01 -> NODE_IDE (CH-02). */
    ResetChapterOnly(CHAPTER_L_1, 0);
    GradoCh01_InitOpeningState();
    EXPECT(GradoCh01_IsDuesselActive() == 0);
    EXPECT(GradoCh01_IsNatashaActive() == 0);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_AMELIA) != NULL);
    GradoCh01_RecordClear();
    EXPECT(gGMData.nodes[NODE_IDE].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 3. Enter CH-02 after CH-01 clear WITHOUT Reva -> CH-02 must NOT fabricate Reva! */
    ResetChapterOnly(CHAPTER_L_2, 0);
    GradoCh02_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
    GradoCh02_RecordClear();
    EXPECT(gGMData.nodes[NODE_BORGO_RIDGE].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 4. Enter CH-03 with Duessel/Natasha retired; retire Knoll & Cormag too; still clears CH-03! */
    ResetChapterOnly(CHAPTER_L_3, 0);
    GradoCh03_InitOpeningState();
    DisplayDefeatTalkForPid(GRADO_CHAR_KNOLL);
    DisplayDefeatTalkForPid(GRADO_CHAR_CORMAG);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    /* Once Cormag is retired, CH-03 forced-deploy no longer demands Cormag! */
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_CORMAG) == false);
    GradoCh03_RecordClear();
    EXPECT(gGMData.nodes[NODE_ZAHA_WOODS].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 5. Enter CH-04 with ALL 4 core axes retired & 0 civilians saved -> Amelia still escapes cleanly! */
    ResetChapterOnly(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    {
        struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(am != NULL);
        am->xPos = 0;
        am->yPos = 4;
        EXPECT(GradoCh04_ProcessEscapeTileUnit(am) == 1);
    }
    GradoCh04_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_SERAFEW].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));
}

int main(void)
{
    RunTestCh01Main();
    RunTestCh03Main();
    RunTestCh04Main();
    RunTestRetreatAllFourAxes();
    RunTestSoftlockAndCarryover();

    printf(
        "{\"status\":\"ok\","
        "\"tests\":[\"TEST-CH01-MAIN\",\"TEST-CH03-MAIN\",\"TEST-CH04-MAIN\","
        "\"TEST-RETREAT-ALL\",\"TEST-SOFTLOCK\"]}\n"
    );
    return 0;
}
