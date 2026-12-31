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
#include "bmtrick.h"
#include "chap_title.h"
#include "eventscript.h"
#include "expansion_bgm.h"
#include "expansion_config.h"
#include "fontgrp.h"
#include "hardware.h"
#include "popup.h"
#include "worldmap.h"
#include "uimenu.h"
#include "bmmenu.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "cp_data.h"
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
struct LCDControlBuffer gLCDControlBuffer;
u16 gPaletteBuffer[0x200] = { 0 };
s8 sModifiedPalette = 0;
u8 gGenericBuffer[0x2000];
struct GMapData gGMData;
struct Struct030017A0 gDungeonState;
struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };
struct Font * gActiveFont = NULL;
struct Font gDefaultFont;

static CONST_DATA struct ClassData sEmptyClassData = { .number = 0 };
static int sBonusApplyCount[0x100];
static int sLastBonusLevelCount[0x100];
static int sDefeatTalkCount = 0;
static u16 sLastDefeatMsg = 0;
static int sEndingEventCalled = 0;
static const u16 * sLastCalledEvent = NULL;
static const u16 * sLastBattleEvent = NULL;
static int sTestBattleEventActive = 0;
static int sTestMuActive = 0;
static int sLastMnc2Chapter = -1;
static u16 sDisplayedMsgs[32];
static int sDisplayedMsgCount = 0;
static u16 sLastMsgBeforeGiveItem = 0;
static int sPopupItemGotCount = 0;
static u16 sLastPopupItem = 0;
static int sPopupGoldGotCount = 0;
static u32 sLastPopupGold = 0;
static int sOverflowConvoyCount = 0;
static u16 sLastOverflowItem = 0;
static int sAutoRunCalledEvents = 0;
static int sVanillaChestOpeningCalled = 0;
static int sGameOverEventCalled = 0;
static int sPillagePopupCount = 0;
static u16 sLastTileChangeId = 0xFFFF;
static int sTileChangeCallCount = 0;
static u8 sTestBmMapUnitRows[20][20];
static u8 * sTestBmMapUnitPtrs[20];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[20][20];
static u8 * sTestBmMapTerrainPtrs[20];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
static u16 sTestBmMapBaseTileRows[20][20];
static u16 * sTestBmMapBaseTilePtrs[20];
u16 ** gBmMapBaseTiles = sTestBmMapBaseTilePtrs;
static u8 sTestTilesetTerrainLookup[1024];
u8 * gTilesetTerrainLookup = sTestTilesetTerrainLookup;
struct Vec2 gBmMapSize = { 18, 14 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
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
extern void GradoCh03_CanActiveBlueCaptureBanner(void);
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
extern int GradoCh04_RecordAutonomousCivilianEscape(u8 pid);
extern int GradoCh04_CountRemainingBlueUnits(void);
extern int GradoCh04_ProcessEscapeTileUnit(struct Unit * unit);
extern void GradoCh04_SpawnReinforceWave1(int turnNumber);
extern void GradoCh04_SpawnReinforceWave2(void);
extern void GradoCh04_RecordClear(void);

extern bool IsCharacterForceDeployed_(u16 pid);
extern void DisplayDefeatTalkForPid(u8 pid);
extern s8 CheckBattleDefeatTalk(u8 pid);
extern void StartAvailableTileEvent(s8 x, s8 y);
extern void StartAvailableChestTileEvent(s8 x, s8 y);
extern bool IsThereClosedChestAt(s8 x, s8 y);
extern s8 CheckForWaitEvents(void);
extern void RunWaitEvents(void);
extern s8 CanUnitSeize(struct Unit * unit);
extern u8 VisitCommandUsability(const struct MenuItemDef * def, int number);
extern s8 AiEscapeAction(struct CpPerformProc * proc);
extern s8 AiPillageAction(struct CpPerformProc * proc);
extern int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId);
extern struct BattleTalkExtEnt gBattleTalkList[];
extern struct DefeatTalkEnt gDefeatTalkList[];

#include "tileconfig1_terrains.h"
#include "ch03_map_tiles.h"

static void TestInitTileConfiguration1Lookup(void)
{
    memcpy(sTestTilesetTerrainLookup, sRealTileConfig1Terrains, sizeof(sTestTilesetTerrainLookup));
}

void RefreshTerrainBmMap(void)
{
    int ix, iy;

    for (iy = 0; iy < gBmMapSize.y; iy++)
        for (ix = 0; ix < gBmMapSize.x; ix++)
            gBmMapTerrain[iy][ix] = gTilesetTerrainLookup[(gBmMapBaseTiles[iy][ix] >> 2) & 0x3FFu];
}

static void TestSetupChapterMapTiles(u8 chapterIndex)
{
    int ix, iy;

    TestInitTileConfiguration1Lookup();
    if (chapterIndex == CHAPTER_L_1)
    {
        gBmMapSize.x = 17;
        gBmMapSize.y = 12;
    }
    else if (chapterIndex == CHAPTER_L_3)
    {
        gBmMapSize.x = 17;
        gBmMapSize.y = 13;
    }
    else if (chapterIndex == CHAPTER_L_4)
    {
        gBmMapSize.x = 18;
        gBmMapSize.y = 13;
    }
    else
    {
        gBmMapSize.x = 18;
        gBmMapSize.y = 14;
    }

    for (iy = 0; iy < 20; iy++)
        for (ix = 0; ix < 20; ix++)
            sTestBmMapBaseTileRows[iy][ix] = 0x000C; /* TERRAIN_PLAINS */

    if (chapterIndex == CHAPTER_L_1)
    {
        sTestBmMapBaseTileRows[4][5] = 0x0DA0;  /* Village 1 (5,4) */
        sTestBmMapBaseTileRows[7][11] = 0x0DA0; /* Village 2 (11,7) */
        sTestBmMapBaseTileRows[5][8] = 0x0C90;  /* House (8,5) */
    }
    else if (chapterIndex == CHAPTER_L_3)
    {
        for (iy = 0; iy < 13; iy++)
            for (ix = 0; ix < 17; ix++)
                sTestBmMapBaseTileRows[iy][ix] = sRealCh03BaseTiles[iy][ix];
    }
    else if (chapterIndex == CHAPTER_L_4)
    {
        sTestBmMapBaseTileRows[5][9] = 0x0DA0;  /* Village (9,5) */
        sTestBmMapBaseTileRows[10][5] = 0x0C90; /* House (5,10) */
        sTestBmMapBaseTileRows[3][14] = 0x0084; /* Chest (14,3) */
    }
    RefreshTerrainBmMap();
}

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
    memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
    gActiveUnit = NULL;
    sDefeatTalkCount = 0;
    sLastDefeatMsg = 0;
    sEndingEventCalled = 0;
    sLastCalledEvent = NULL;
    sLastBattleEvent = NULL;
    sTestBattleEventActive = 0;
    sTestMuActive = 0;
    sLastMnc2Chapter = -1;
    sDisplayedMsgCount = 0;
    sLastMsgBeforeGiveItem = 0;
    sPopupItemGotCount = 0;
    sLastPopupItem = 0;
    sPopupGoldGotCount = 0;
    sLastPopupGold = 0;
    sOverflowConvoyCount = 0;
    sLastOverflowItem = 0;
    sAutoRunCalledEvents = 0;
    sVanillaChestOpeningCalled = 0;
    sGameOverEventCalled = 0;
    sPillagePopupCount = 0;
    sLastTileChangeId = 0xFFFF;
    sTileChangeCallCount = 0;
    memset(&gAiDecision, 0, sizeof(gAiDecision));

    for (y = 0; y < 20; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        sTestBmMapBaseTilePtrs[y] = sTestBmMapBaseTileRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], 1, sizeof(sTestBmMapTerrainRows[y]));
    }

    memset(sBonusApplyCount, 0, sizeof(sBonusApplyCount));
    memset(sLastBonusLevelCount, 0, sizeof(sLastBonusLevelCount));
    InitUnits();
    ClearTraps();

    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
    gPlaySt.config.controller = 1; /* Default Normal difficulty (Easy uses controller=0). */
    gPlaySt.partyGoldAmount = 1000;
    TestSetupChapterMapTiles(chapterIndex);
    ResetPermanentFlags();
}

static void ResetChapterOnly(u8 chapterIndex, u8 chapterStateBits)
{
    int i;

    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    for (i = 0; i < 50; i++)
    {
        gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1);
        gUnitArrayRed[i].pClassData = &sEmptyClassData;
    }
    for (i = 0; i < 20; i++)
    {
        gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1);
        gUnitArrayGreen[i].pClassData = &sEmptyClassData;
    }
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    gActiveUnit = NULL;
    sEndingEventCalled = 0;
    sLastCalledEvent = NULL;
    sLastBattleEvent = NULL;
    sTestBattleEventActive = 0;
    sLastMnc2Chapter = -1;
    sDisplayedMsgCount = 0;
    sVanillaChestOpeningCalled = 0;
    sGameOverEventCalled = 0;
    sPillagePopupCount = 0;
    sLastTileChangeId = 0xFFFF;
    sTileChangeCallCount = 0;
    ClearTraps();
    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
    gPlaySt.config.controller = 1;
    TestSetupChapterMapTiles(chapterIndex);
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
        unit->pClassData = &sEmptyClassData;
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

void UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit == NULL || unit->pCharacterData == NULL)
        return;
    sBonusApplyCount[unit->index]++;
    sLastBonusLevelCount[unit->index] = levelCount;
}

int GetUnitAid(struct Unit * unit)
{
    if (unit == NULL || unit->pCharacterData == NULL || unit->pClassData == NULL)
        return 0;
    if (!(UNIT_CATTRIBUTES(unit) & (CA_MOUNTED | CA_PEGASUS | CA_WYVERN)))
        return UNIT_CON(unit) - 1;
    if (UNIT_CATTRIBUTES(unit) & CA_FEMALE)
        return 20 - UNIT_CON(unit);
    return 25 - UNIT_CON(unit);
}

bool CanUnitRescue(struct Unit * actor, struct Unit * target)
{
    int actorAid = GetUnitAid(actor);
    int targetCon = UNIT_CON(target);
    return (actorAid >= targetCon) ? TRUE : FALSE;
}

struct Unit * LoadUnit(const struct UnitDefinition * d)
{
    int faction;
    struct Unit * u = NULL;
    const struct CharacterData * cdata;
    const struct ClassData * cls;
    int k;

    if (d == NULL || d->charIndex == 0)
        return NULL;

    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE
            : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN
            : FACTION_RED;

    if (faction == FACTION_BLUE)
        u = GetUnitFromCharId(d->charIndex);
    if (u == NULL)
        u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);

    cdata = GetCharacterData(d->charIndex);
    EXPECT(cdata != NULL);
    cls = GetClassData(d->classIndex != 0 ? d->classIndex : cdata->defaultClass);
    EXPECT(cls != NULL);

    u->pCharacterData = cdata;
    u->pClassData = cls;
    u->level = d->level;
    /* Mirror real src/bmunit.c:UnitLoadStatsFromChracter (class_base + personal_base). */
    u->maxHP = (s8)(cdata->baseHP + cls->baseHP);
    if (u->maxHP <= 0)
        u->maxHP = 20;
    u->curHP = u->maxHP;
    u->pow = (s8)(cdata->basePow + cls->basePow);
    u->skl = (s8)(cdata->baseSkl + cls->baseSkl);
    u->spd = (s8)(cdata->baseSpd + cls->baseSpd);
    u->def = (s8)(cdata->baseDef + cls->baseDef);
    u->res = (s8)(cdata->baseRes + cls->baseRes);
    u->lck = cdata->baseLck;
    u->conBonus = 0;
    for (k = 0; k < 8; k++)
    {
        u8 r = cdata->baseRanks[k];
        if (cls->baseRanks[k] > r)
            r = cls->baseRanks[k];
        u->ranks[k] = r;
    }
    u->xPos = d->xPosition;
    u->yPos = d->yPosition;
    u->ai1 = d->ai[0];
    u->ai2 = d->ai[1];
    for (k = 0; k < 4; k++)
        u->items[k] = d->items[k];
    u->items[4] = 0;
    if (d->itemDrop)
        u->state |= US_DROP_ITEM;
    u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
    return u;
}

int LoadUnits(const struct UnitDefinition * defs)
{
    int idx = 0;

    if (defs == NULL)
        return 0;
    while (defs[idx].charIndex != 0)
    {
        LoadUnit(&defs[idx]);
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

extern CONST_DATA EventListScr EventScr_CommonPrep[];

static int CountUnitItemId(const struct Unit * unit, int itemId)
{
    int i;
    int count = 0;

    if (unit == NULL)
        return 0;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if ((unit->items[i] & 0xFF) == itemId)
            count++;
    return count;
}

static int CountConvoyItemId(int itemId)
{
    int i;
    int count = 0;

    for (i = 0; i < 200; i++)
        if ((sTestConvoyItems[i] & 0xFF) == itemId)
            count++;
    return count;
}

static void TestHandleGiveItemTo(struct Unit * target, u16 item)
{
    sPopupItemGotCount++;
    sLastPopupItem = (u16)(item & 0xFF);
    if (target == NULL)
        return;
    if (!UnitAddItem(target, MakeNewItem(item)))
    {
        /* Mirrors HandleNewItemGetFromDrop convoy/overflow handling when all 5 slots are full. */
        int ci;
        sOverflowConvoyCount++;
        sLastOverflowItem = (u16)(item & 0xFF);
        for (ci = 0; ci < 200; ci++)
        {
            if (sTestConvoyItems[ci] == 0)
            {
                sTestConvoyItems[ci] = (u16)MakeNewItem(item);
                break;
            }
        }
    }
}

static const EventScr * FindEventLabel(const EventScr * start, u16 labelId)
{
    const EventScr * pc = start;
    int guard = 0;

    while (guard++ < 512)
    {
        u32 word0 = (u32)pc[0];
        u16 head = (u16)(word0 & 0xFFFFu);
        u16 arg0 = (u16)((word0 >> 16) & 0xFFFFu);
        u8 cmd = (u8)((head >> 8) & 0xFFu);
        u8 len = (u8)((head >> 4) & 0x0Fu);
        int words = (len >= 2) ? (len / 2) : 1;

        if (cmd == EV_CMD_LABEL && arg0 == labelId)
            return pc;
        if (cmd == EV_CMD_END)
            break;
        pc += words;
    }
    return NULL;
}

/* Executes compiled FE8 EventScr bytecode (ASMC, SVAL, BEQ/BNE, GOTO, CALL, GIVEITEMTO, TEXTSHOW, MNC2, ENDA). */
static void RunCompiledEventScr(const EventScr * scr)
{
    const EventScr * pc = scr;
    int steps = 0;

    if (scr == NULL)
        return;

    while (steps++ < 512)
    {
        u32 word0 = (u32)pc[0];
        u16 head = (u16)(word0 & 0xFFFFu);
        u16 arg0 = (u16)((word0 >> 16) & 0xFFFFu);
        u8 cmd = (u8)((head >> 8) & 0xFFu);
        u8 len = (u8)((head >> 4) & 0x0Fu);
        u8 sub = (u8)(head & 0x0Fu);
        int words = (len >= 2) ? (len / 2) : 1;

        if (cmd == EV_CMD_END)
            return;

        if (cmd == EV_CMD_ASMC)
        {
            void (*fn)(void) = (void (*)(void))(uintptr_t)pc[1];
            EXPECT(fn != NULL);
            fn();
        }
        else if (cmd == EV_CMD_SVAL)
        {
            if (arg0 < EVENT_SLOT_COUNT)
                gEventSlots[arg0] = (u32)pc[1];
        }
        else if (cmd == EV_CMD_EVSET)
        {
            if (sub == EVSUBCMD_ENUT)
                SetFlag(arg0);
            else if (sub == EVSUBCMD_ENUF)
                ClearFlag(arg0);
        }
        else if (cmd == EV_CMD_EVCHECK && sub == EVSUBCMD_CHECK_EVENTID)
        {
            gEventSlots[EVT_SLOT_C] = CheckFlag(arg0) ? 1 : 0;
        }
        else if (cmd == EV_CMD_GOTO)
        {
            const EventScr * target = FindEventLabel(scr, arg0);
            EXPECT(target != NULL);
            pc = target;
            continue;
        }
        else if (cmd == EV_CMD_BRANCH)
        {
            u16 s1 = (u16)(pc[1] & 0xFFFFu);
            u16 s2 = (u16)((pc[1] >> 16) & 0xFFFFu);
            int take = 0;
            if (sub == EVSUBCMD_BEQ)
                take = (gEventSlots[s1] == gEventSlots[s2]);
            else if (sub == EVSUBCMD_BNE)
                take = (gEventSlots[s1] != gEventSlots[s2]);
            if (take)
            {
                const EventScr * target = FindEventLabel(scr, arg0);
                EXPECT(target != NULL);
                pc = target;
                continue;
            }
        }
        else if (cmd == EV_CMD_CALL)
        {
            const EventScr * subscr = (const EventScr *)(uintptr_t)pc[1];
            if (subscr != NULL && subscr != EventScr_CommonPrep)
                RunCompiledEventScr(subscr);
        }
        else if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTO)
        {
            struct Unit * target = NULL;
            sLastMsgBeforeGiveItem = (sDisplayedMsgCount > 0)
                ? sDisplayedMsgs[sDisplayedMsgCount - 1]
                : 0;
            if ((s16)arg0 == CHAR_EVT_ACTIVE_UNIT)
                target = gActiveUnit;
            else if (arg0 == CHAR_EVT_PLAYER_LEADER)
                target = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            else
                target = GetUnitFromCharId(arg0);
            TestHandleGiveItemTo(target, (u16)gEventSlots[EVT_SLOT_3]);
        }
        else if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTOMAIN)
        {
            struct Unit * target = NULL;
            if ((s16)arg0 == CHAR_EVT_ACTIVE_UNIT)
                target = gActiveUnit;
            else if (arg0 == CHAR_EVT_PLAYER_LEADER)
                target = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            else
                target = GetUnitFromCharId(arg0);
            EXPECT(target != NULL && UNIT_FACTION(target) == FACTION_BLUE);
            gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
            sPopupGoldGotCount++;
            sLastPopupGold = gEventSlots[EVT_SLOT_3];
        }
        else if (cmd == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (sDisplayedMsgCount < 32)
                sDisplayedMsgs[sDisplayedMsgCount++] = arg0;
        }
        else if (cmd == EV_CMD_CHANGECHAPTER)
        {
            sLastMnc2Chapter = (int)arg0;
        }

        pc += words;
    }
    FailTest("EventScr exceeded max step count", __LINE__);
}

static bool TestMsgWasDisplayed(u16 msgId)
{
    int i;
    for (i = 0; i < sDisplayedMsgCount; i++)
        if (sDisplayedMsgs[i] == msgId)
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

/* Mirrors src/eventinfo.c::RunPhaseSwitchEvents / EvCheck02_TURN on compiled turnBasedEvents. */
static void RunChapterTurnEvents(int turnNumber, int faction)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    gPlaySt.chapterTurnNumber = (u16)turnNumber;
    gPlaySt.faction = (u8)faction;

    if (grp == NULL || grp->turnBasedEvents == NULL)
        return;

    scr = grp->turnBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 entFlag = (u16)((scr[0] >> 16) & 0xFFFFu);

        if (cmd == EVT_LIST_CMD_TURN)
        {
            int turn = (int)(scr[2] & 0xFFu);
            int maxTurn = (int)((scr[2] >> 8) & 0xFFu);
            int evtFaction = (int)((scr[2] >> 16) & 0xFFFFu);
            if (maxTurn == 0)
                maxTurn = turn;
            else if (maxTurn == 0xFF)
                maxTurn = 0x7FFFFFFF;

            if ((entFlag == 0 || !CheckFlag(entFlag))
                && turn <= turnNumber && turnNumber <= maxTurn
                && faction == evtFaction)
            {
                if (entFlag != 0)
                    SetFlag(entFlag);
                sLastCalledEvent = (const u16 *)(uintptr_t)scr[1];
                RunCompiledEventScr((const EventScr *)(uintptr_t)scr[1]);
            }
            scr += 3;
        }
        else
        {
            scr += 3;
        }
    }
}

/* Mirrors src/eventinfo.c::EvCheck03_CHAR on compiled characterBasedEvents. */
static void RunChapterCharEvent(u8 pidA, u8 pidB)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (grp == NULL || grp->characterBasedEvents == NULL)
        return;

    scr = grp->characterBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 entFlag = (u16)((scr[0] >> 16) & 0xFFFFu);

        if (cmd == EVT_LIST_CMD_CHAR)
        {
            u8 evtPidA = (u8)(scr[2] & 0xFFu);
            u8 evtPidB = (u8)((scr[2] >> 8) & 0xFFu);
            if ((entFlag == 0 || !CheckFlag(entFlag))
                && ((evtPidA == 0 || evtPidA == pidA) && evtPidB == pidB))
            {
                if (entFlag != 0)
                    SetFlag(entFlag);
                sLastCalledEvent = (const u16 *)(uintptr_t)scr[1];
                RunCompiledEventScr((const EventScr *)(uintptr_t)scr[1]);
                return;
            }
            scr += 4;
        }
        else
        {
            scr += 3;
        }
    }
}

/* Mirrors src/eventinfo.c::RunWaitEvents on compiled miscBasedEvents (AREA, DefeatAll/DefeatBoss/AFEV). */
static void RunChapterWaitEvents(void)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (CountFactionUnits(FACTION_RED, 0) == 0)
        SetFlag(EVFLAG_DEFEAT_ALL);
    else
        ClearFlag(EVFLAG_DEFEAT_ALL);

    if (CheckFlag(EVFLAG_GAMEOVER))
        return;
    if (grp == NULL || grp->miscBasedEvents == NULL)
        return;

    scr = grp->miscBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 entFlag = (u16)((scr[0] >> 16) & 0xFFFFu);

        if (cmd == EVT_LIST_CMD_AREA)
        {
            if (entFlag == 0 || !CheckFlag(entFlag))
            {
                s8 x1 = (s8)(scr[2] & 0xFFu);
                s8 y1 = (s8)((scr[2] >> 8) & 0xFFu);
                s8 x2 = (s8)((scr[2] >> 16) & 0xFFu);
                s8 y2 = (s8)((scr[2] >> 24) & 0xFFu);
                if (gActiveUnit != NULL
                    && gActiveUnit->xPos >= x1 && gActiveUnit->xPos <= x2
                    && gActiveUnit->yPos >= y1 && gActiveUnit->yPos <= y2)
                {
                    if (entFlag != 0)
                        SetFlag(entFlag);
                    sLastCalledEvent = (const u16 *)(uintptr_t)scr[1];
                    RunCompiledEventScr((const EventScr *)(uintptr_t)scr[1]);
                }
            }
            scr += 3;
        }
        else if (cmd == EVT_LIST_CMD_FLAG)
        {
            u16 trigFlag = (u16)(scr[2] & 0xFFFFu);
            if ((entFlag == 0 || !CheckFlag(entFlag)) && (trigFlag == 0 || CheckFlag(trigFlag)))
            {
                if (entFlag != 0)
                    SetFlag(entFlag);
                sLastCalledEvent = (const u16 *)(uintptr_t)scr[1];
                RunCompiledEventScr((const EventScr *)(uintptr_t)scr[1]);
            }
            scr += 3;
        }
        else
        {
            scr += 3;
        }
    }
}

bool8 HasConvoyAccess(void) { return TRUE; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * def, int number) { (void)def; (void)number; return MENU_ENABLED; }
struct MenuProc * StartMenu(const struct MenuDef * def, ProcPtr parent) { (void)def; (void)parent; return NULL; }
void StartArmoryScreen(struct Unit * unit, const u16 * list, ProcPtr parent) { (void)unit; (void)list; (void)parent; }
void CallEvent(const u16 * events, u8 execType)
{
    (void)execType;
    sEndingEventCalled++;
    sLastCalledEvent = events;
    if (sAutoRunCalledEvents && events != NULL)
        RunCompiledEventScr((const EventScr *)events);
}
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 msg) { sDefeatTalkCount++; sLastDefeatMsg = msg; }
void CallBattleQuoteEventInBattle(u16 msg) { sDefeatTalkCount++; sLastDefeatMsg = msg; }
void EventEngine_CreateBattle(const u16 * events) { sDefeatTalkCount++; sLastBattleEvent = events; }
int BattleEventEngineExists(void) { return sTestBattleEventActive; }
bool MuExistsActive(void) { return sTestMuActive ? TRUE : FALSE; }
u32 GetBattleMapKind(void) { return 0; }

/* Stubs required to link real eventinfo.c (StartAvailableTileEvent, RunWaitEvents), bmtrick.c, and cp_perform.c. */
struct ActiveEventRegistry gActiveEventRegistry;
struct AiState gAiState;
struct AiDecision gAiDecision;
struct UnitDefinition gUnitDefSumDK[2];
void RefreshAllies(void) {}
int GetConvoyItemSlot(int item) { (void)item; return -1; }
int GetItemIndex(int item) { return item & 0xFF; }
int AreAnyEnemyUnitDead(void)
{
    return CountFactionUnits(FACTION_RED, 0) > 0 ? 1 : 0;
}
u16 CountAvailableBlueUnits(void)
{
    int i;
    u16 result = 0;

    for (i = 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u))
            continue;
        if (u->state & US_UNAVAILABLE)
            continue;
        result++;
    }
    return result;
}
void CallGameOverEvent(void)
{
    sGameOverEventCalled++;
}
void CallTileChangeEvent(u16 tileChangeIndex)
{
    sTileChangeCallCount++;
    sLastTileChangeId = tileChangeIndex;
    if (!IsMapChangeEnabled((int)(s16)tileChangeIndex))
    {
        ApplyMapChangesById((int)(s16)tileChangeIndex);
        EnableMapChange((int)(s16)tileChangeIndex);
        RefreshTerrainBmMap();
    }
}
void ActionStaffDoorChestUseItem(ProcPtr proc) { (void)proc; }
void m4aSongNumStart(u16 songId) { (void)songId; }
ProcPtr NewPopup_Simple(const struct PopupInstruction * inst, int clock, int winStyle, ProcPtr parent)
{
    (void)inst;
    (void)clock;
    (void)winStyle;
    (void)parent;
    sPillagePopupCount++;
    return NULL;
}
int NextRN_100(void) { return 0; }
int GetUnitLuck(struct Unit * unit) { return unit != NULL ? (int)unit->lck : 0; }
void CallChestOpeningEvent(u16 tileChangeIndex, u16 idr) { (void)tileChangeIndex; (void)idr; sVanillaChestOpeningCalled++; }
void StartArmoryScreenOrphaned(struct Unit * unit, u16 * shopItems) { (void)unit; (void)shopItems; }
void StartVendorScreenOrphaned(struct Unit * unit, u16 * shopItems) { (void)unit; (void)shopItems; }
void StartSecretShopScreenOrphaned(struct Unit * unit, u16 * shopItems) { (void)unit; (void)shopItems; }
s8 AiCountEnemyInRangeOrTryMoveToSpecificPosition(const void * arg) { (void)arg; return 0; }
s8 AiFunc_RestartDecisionState(const void * arg) { (void)arg; return 0; }
s8 AiFunc_CountEnemiesInRange(const void * arg) { (void)arg; return 0; }
s8 AiFunc_StoreAiCounter(const void * arg) { (void)arg; return 0; }
s8 AiTryUseNightmareStaff(const void * arg) { (void)arg; return 0; }
s8 AiDecideNightmareStaff(const void * arg) { (void)arg; return 0; }
s8 AiTryDKSummon(const void * arg) { (void)arg; return 0; }
s8 AiDecideDKSummon(const void * arg) { (void)arg; return 0; }
s8 AiFunc_FindLeaderCombatTarget(const void * arg) { (void)arg; return 0; }
s8 AiFunc_AttackStoredTargetOrMoveToward(const void * arg) { (void)arg; return 0; }
s8 AiFunc_TryHealStaffByChance(const void * arg) { (void)arg; return 0; }
s8 AiFunc_TrySpecialItemsByChance(const void * arg) { (void)arg; return 0; }
s8 AiFunc_CheckUnitInBoundingBox(const void * arg) { (void)arg; return 0; }
s8 AiFunc_MoveTowardsInputPosition(const void * arg) { (void)arg; return 0; }
void ExpansionBgm_Start(enum ExpansionBgmContext context, int fallbackSong, int speed, struct MusicPlayerInfo * player)
{
    (void)context;
    (void)fallbackSong;
    (void)speed;
    (void)player;
}
void SetBlendConfig(u16 effect, u8 coeffA, u8 coeffB, u8 blendY) { (void)effect; (void)coeffA; (void)coeffB; (void)blendY; }
bool IsUnitMagicSealed(struct Unit * unit) { (void)unit; return FALSE; }
int GetUnitItemSlot(struct Unit * unit, int itemIndex) { (void)unit; (void)itemIndex; return -1; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
static struct SMSHandle sTestSmsHandles[100];

void RefreshEntityBmMaps(void)
{
    int y, i;
    int maxX = (gBmMapSize.x > 0 && gBmMapSize.x <= 20) ? gBmMapSize.x : 20;
    int maxY = (gBmMapSize.y > 0 && gBmMapSize.y <= 20) ? gBmMapSize.y : 20;

    for (y = 0; y < 20; y++)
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
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { 0 };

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
    return (charId >= 1 && charId <= 0x100) ? &gCharacterData[charId - 1] : NULL;
}
const struct ClassData * GetClassData(int classId)
{
    return (classId >= 1 && classId <= 0x100) ? &gClassData[classId - 1] : &sEmptyClassData;
}
void InitUnits(void)
{
    int i;
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    for (i = 0; i < 62; i++) { gUnitArrayBlue[i].index = (u8)(FACTION_BLUE + i + 1); gUnitArrayBlue[i].pClassData = &sEmptyClassData; }
    for (i = 0; i < 50; i++) { gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1); gUnitArrayRed[i].pClassData = &sEmptyClassData; }
    for (i = 0; i < 20; i++) { gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1); gUnitArrayGreen[i].pClassData = &sEmptyClassData; }
    for (i = 0; i < 5; i++) { gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1); gUnitArrayPurple[i].pClassData = &sEmptyClassData; }
}
int GetUnitMaxHp(struct Unit * unit) { return (unit != NULL && unit->maxHP > 0) ? unit->maxHP : 20; }
void SetUnitHp(struct Unit * unit, int value) { if (unit != NULL) unit->curHP = (s8)value; }
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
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

    /* Negative control (4934564883): X6 residue soldier acting on red phase (distance 0)
     * MUST NOT trigger player-proximity omen; only a FACTION_BLUE unit within distance 2 does! */
    {
        struct Unit * residue = GetUnitFromCharId(GRADO_CHAR_CH01_RESIDUE_SOLDIER);
        EXPECT(residue != NULL && UNIT_FACTION(residue) == FACTION_RED);
        gActiveUnit = residue;
        GradoCh01_CheckBossDamagedAggro();
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(!CheckFlag(EVFLAG_TMP(16)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_OMEN, CHAPTER_L_1, &val) != GRADO_STATE_VALUE_VALID || val == 0);

        amelia->xPos = (s8)(residue->xPos - 2);
        amelia->yPos = residue->yPos;
        gActiveUnit = amelia;
        GradoCh01_CheckBossDamagedAggro();
        EXPECT(gEventSlots[EVT_SLOT_C] == 1);
        EXPECT(CheckFlag(EVFLAG_TMP(16)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_OMEN, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* Garr damage aggro + finite reinforcements (Easy vs Normal vs Hard). */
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

    /* Easy mode (New Game Easy: !PLAY_FLAG_HARD && config.controller == 0) omits Wave 2. */
    ResetTestWorld(CHAPTER_L_1, 0);
    gPlaySt.config.controller = 0;
    EXPECT(Grado_IsEasyMode() == 1);
    GradoCh01_InitOpeningState();
    gPlaySt.chapterTurnNumber = 4;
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
    EXPECT(switched == 3);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN) == NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Clear awards 1,500G, records GRADO_FLAG_CH03_CLEAR + GRADO_FLAG_CH03_WYVERN_KEPT, sets NODE_ZAHA_WOODS. */
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh03_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1500);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_CLEAR, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 3);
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

    /* Regression (4934564247): lethal combat hit (0 HP / crit) invokes gDefeatTalkList ->
     * EventScr_GradoCh03_BaldricWithdraw, sets BALDRIC_GONE & EVFLAG_TMP(19), stays battle-safe
     * (does not null pCharacterData mid-battle), and is idempotent with GradoCh03_CheckBaldricWithdraw! */
    ResetTestWorld(CHAPTER_L_3, 0);
    GradoCh03_InitOpeningState();
    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    EXPECT(baldric != NULL);
    baldric->curHP = 0;
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_BALDRIC) == 1);
    DisplayDefeatTalkForPid(GRADO_CHAR_BALDRIC);
    EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh03_BaldricWithdraw);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    sDisplayedMsgCount = 0;
    sTestBattleEventActive = 1;
    RunCompiledEventScr(EventScr_GradoCh03_BaldricWithdraw);
    sTestBattleEventActive = 0;
    EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW));
    EXPECT(CheckFlag(EVFLAG_TMP(19)));
    EXPECT(baldric->pCharacterData != NULL); /* Safe for subsequent KillUnitOnCombatDeath! */
    ClearUnit(baldric); /* Simulate KillUnitOnCombatDeath removing FACTION_RED unit. */
    /* Idempotency: post-action hook and repeated defeat script must NEVER fire twice! */
    GradoCh03_CheckBaldricWithdraw();
    EXPECT(gEventSlots[EVT_SLOT_C] == 0);
    sDisplayedMsgCount = 0;
    RunCompiledEventScr(EventScr_GradoCh03_BaldricWithdraw);
    EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW));
    {
        int redBefore = CountFactionUnits(FACTION_RED, 0);
        GradoCh03_SpawnReinforceWave(3);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redBefore);
    }

    /* Regression (4934564314): Red unit stepping on Command Banner (8,2) must NOT consume
     * EVFLAG_TMP(21) or trigger banner capture; a subsequent FACTION_BLUE unit succeeds once! */
    ResetTestWorld(CHAPTER_L_3, 0);
    GradoCh03_InitOpeningState();
    {
        struct Unit * holdout = GetUnitFromCharId(GRADO_CHAR_CH03_HOLDOUT_WYVERN);
        struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(holdout != NULL && UNIT_FACTION(holdout) == FACTION_RED && amelia != NULL);
        holdout->xPos = 8;
        holdout->yPos = 2;
        gActiveUnit = holdout;
        RunChapterWaitEvents();
        EXPECT(!CheckFlag(EVFLAG_TMP(21)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, &val) != GRADO_STATE_VALUE_VALID || val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_OMEN, CHAPTER_L_3, &val) != GRADO_STATE_VALUE_VALID || val == 0);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) != NULL);

        amelia->xPos = 8;
        amelia->yPos = 2;
        gActiveUnit = amelia;
        RunChapterWaitEvents();
        EXPECT(CheckFlag(EVFLAG_TMP(21)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_OMEN, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 3);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL);

        /* Re-entering (8,2) with a blue unit is a no-op once EVFLAG_TMP(21) is consumed. */
        GradoCh03_CanActiveBlueCaptureBanner();
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
    }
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

    /* Regressions (4934564467, 4934564551, 4934564940):
     * Exercise real StartAvailableChestTileEvent(14, 3) -> native_flags.c::StartAvailableTileEvent ->
     * EventScr_GradoCh04_OpenChest -> GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)!
     * First with Amelia (0 Lockpicks -> 1 Lockpick!), verifying exact count delta +1 and no replay double-grant. */
    gActiveUnit = amelia;
    amelia->xPos = 14;
    amelia->yPos = 3;
    goldBefore = gPlaySt.partyGoldAmount;
    EXPECT(CountUnitItemId(amelia, ITEM_LOCKPICK) == 0);
    EXPECT(IsThereClosedChestAt(14, 3) == true);
    sAutoRunCalledEvents = 1;
    StartAvailableChestTileEvent(14, 3);
    sAutoRunCalledEvents = 0;
    EXPECT(sVanillaChestOpeningCalled == 0);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh04_OpenChest);
    EXPECT(CheckFlag(EVFLAG_TMP(27)));
    EXPECT(IsThereClosedChestAt(14, 3) == false);
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 800);
    EXPECT(CountUnitItemId(amelia, ITEM_LOCKPICK) == 1);
    EXPECT(sPopupItemGotCount == 1 && sLastPopupItem == ITEM_LOCKPICK);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CHEST, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    /* Replay via tile command AND direct EventScr replay must NOT double-grant gold or Lockpick! */
    sAutoRunCalledEvents = 1;
    StartAvailableChestTileEvent(14, 3);
    RunCompiledEventScr(EventScr_GradoCh04_OpenChest);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 800);
    EXPECT(CountUnitItemId(amelia, ITEM_LOCKPICK) == 1);
    EXPECT(sPopupItemGotCount == 1);

    /* Regression (4934564989): Red/Green actions MUST NOT trigger Hagen proximity aggro or Cellar omen! */
    {
        struct Unit * hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
        struct Unit * redGuard = GetUnitFromCharId(GRADO_CHAR_CH04_GUARD_TROOP);
        struct Unit * c1 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01);
        EXPECT(hagen != NULL && redGuard != NULL && c1 != NULL);
        EXPECT(hagen->ai1 == AI_A_03 && hagen->ai2 == AI_B_03);
        gActiveUnit = hagen; /* distance 0 to (9,1)! */
        GradoCh04_CheckBossProximityAggro();
        EXPECT(hagen->ai1 == AI_A_03 && hagen->ai2 == AI_B_03);
        EXPECT(!CheckFlag(EVFLAG_TMP(15)));

        redGuard->xPos = 11; redGuard->yPos = 2; /* right on cellar! */
        gActiveUnit = redGuard;
        GradoCh04_CheckBossProximityAggro();
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(!CheckFlag(EVFLAG_TMP(16)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_OMEN, CHAPTER_L_4, &val) != GRADO_STATE_VALUE_VALID || val == 0);

        c1->xPos = 11; c1->yPos = 2;
        gActiveUnit = c1;
        GradoCh04_CheckBossProximityAggro();
        EXPECT(!CheckFlag(EVFLAG_TMP(16)));

        /* Now FACTION_BLUE Amelia approaches Hagen (9,4) and Cellar (11,3): both trigger! */
        amelia->xPos = 9; amelia->yPos = 4;
        gActiveUnit = amelia;
        GradoCh04_CheckBossProximityAggro();
        EXPECT(CheckFlag(EVFLAG_TMP(15)));
        EXPECT(hagen->ai1 == AI_A_00 && hagen->ai2 == AI_B_00);

        amelia->xPos = 11; amelia->yPos = 3;
        gActiveUnit = amelia;
        GradoCh04_CheckBossProximityAggro();
        EXPECT(gEventSlots[EVT_SLOT_C] == 1);
        EXPECT(CheckFlag(EVFLAG_TMP(16)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_OMEN, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* Regression (4934564386): gGreenAiEscapePoints[CHAPTER_L_4] lists (0,3..5) FACING_LEFT,
     * AND native AiEscapeAction records GRADO_RESCUE_CIV_01 before removing CIV_01! */
    {
        const struct AiEscapePt * pts = gGreenAiEscapePoints[CHAPTER_L_4];
        EXPECT(pts != NULL);
        EXPECT(pts[0].x == 0 && pts[0].y == 3 && pts[0].facing == FACING_LEFT);
        EXPECT(pts[1].x == 0 && pts[1].y == 4 && pts[1].facing == FACING_LEFT);
        EXPECT(pts[2].x == 0 && pts[2].y == 5 && pts[2].facing == FACING_LEFT);
        EXPECT(pts[3].x == 0xFF);
    }

    /* Negative control: civilian NOT on escape tile (0, 3..5) must NOT evacuate! */
    civ1 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01);
    civ2 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_02);
    civ3 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_03);
    EXPECT(civ1 != NULL && civ2 != NULL && civ3 != NULL);
    civ1->xPos = 5;
    civ1->yPos = 4;
    EXPECT(GradoCh04_ProcessEscapeTileUnit(civ1) == 0);

    /* Evacuate CIV-01 via real providers/cp_perform.c::AiEscapeAction -> count == 1 and unit removed! */
    civ1->xPos = 0; civ1->yPos = 3;
    gActiveUnit = civ1;
    sTestMuActive = 0;
    EXPECT(AiEscapeAction(NULL) == 1);
    EXPECT(civ1->pCharacterData == NULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Evacuate CIV-02 via AREA escape tile + CIV-03 rescue-carried by Rein on (0,5) -> count == 3! */
    civ2->xPos = 0; civ2->yPos = 4;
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

    /* Regression (4934564551 & 4934564940):
     *   (a) Rein (who already starts with 1 Lockpick) gains +1 Lockpick (1 -> 2), not pre-satisfied!
     *   (b) Full 5-item inventory opener routes Lockpick through GIVEITEMTO overflow/Convoy, never silently dropped! */
    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    GradoCh04_RecruitRein();
    rein = GetUnitFromCharId(GRADO_CHAR_REIN);
    EXPECT(rein != NULL && CountUnitItemId(rein, ITEM_LOCKPICK) == 1);
    gActiveUnit = rein;
    rein->xPos = 14; rein->yPos = 3;
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(14, 3);
    sAutoRunCalledEvents = 0;
    EXPECT(CountUnitItemId(rein, ITEM_LOCKPICK) == 2);

    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    {
        int k;
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = ITEM_LANCE_IRON;
    }
    gActiveUnit = amelia;
    amelia->xPos = 14; amelia->yPos = 3;
    goldBefore = gPlaySt.partyGoldAmount;
    sAutoRunCalledEvents = 1;
    StartAvailableChestTileEvent(14, 3);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 800);
    EXPECT(sPopupItemGotCount == 1 && sLastPopupItem == ITEM_LOCKPICK);
    EXPECT(sOverflowConvoyCount == 1 && sLastOverflowItem == ITEM_LOCKPICK);
    EXPECT((sTestConvoyItems[0] & 0xFF) == ITEM_LOCKPICK);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CHEST, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);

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
            am->pCharacterData = GetCharacterData(GRADO_CHAR_AMELIA);
            am->pClassData = GetClassData(CLASS_RECRUIT);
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
        rv->pCharacterData = GetCharacterData(GRADO_CHAR_REVA);
        rv->pClassData = GetClassData(CLASS_ARCHER_F);
        rn = AllocUnitForFaction(FACTION_BLUE);
        EXPECT(rn != NULL);
        rn->pCharacterData = GetCharacterData(GRADO_CHAR_REIN);
        rn->pClassData = GetClassData(CLASS_THIEF);
        DisplayDefeatTalkForPid(GRADO_CHAR_REVA);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        DisplayDefeatTalkForPid(GRADO_CHAR_REIN);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    }

    /* 5. Every M1/M2 ChapterEventGroup must have non-NULL special event lists (SearchAvailableEvent dereferences them). */
    {
        static const u8 kEarlyChapters[5] = {
            CHAPTER_L_PROLOGUE, CHAPTER_L_1, CHAPTER_L_2, CHAPTER_L_3, CHAPTER_L_4
        };
        for (i = 0; i < 5; i++)
        {
            const struct ChapterEventGroup * grp = GetChapterEventDataPointer(kEarlyChapters[i]);
            EXPECT(grp != NULL);
            EXPECT(grp->turnBasedEvents != NULL);
            EXPECT(grp->characterBasedEvents != NULL);
            EXPECT(grp->locationBasedEvents != NULL);
            EXPECT(grp->miscBasedEvents != NULL);
            EXPECT(grp->specialEventsWhenUnitSelected != NULL);
            EXPECT(grp->specialEventsWhenDestSelected != NULL);
            EXPECT(grp->specialEventsAfterUnitMoved != NULL);
        }
    }

    /* 6. Localized chapter titles exist for all 5 early chapters (titleId 0..4), and titleId 5 returns FALSE. */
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

static void ClearAllRedUnits(void)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u))
            ClearUnit(u);
    }
}

static void VerifySuspendResumePreservesFourRetirements(u8 expectedChapter)
{
    struct GradoStateLoadDiagnostic diag;
    u16 val = 0;
    static const enum GradoStateSymbol kRetSyms[4] = {
        GRADO_STATE_RETREAT_DUESSEL,
        GRADO_STATE_RETREAT_NATASHA,
        GRADO_STATE_RETREAT_KNOLL,
        GRADO_STATE_RETREAT_CORMAG,
    };
    int i;

    gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
    WriteGameSave(SAVE_ID_GAME0);
    WriteSuspendSave(SAVE_ID_SUSPEND);
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
    EXPECT(gPlaySt.chapterIndex == expectedChapter);
    for (i = 0; i < 4; i++)
    {
        if (expectedChapter >= CHAPTER_L_3 || i < 2)
        {
            EXPECT(GradoState_ReadSymbol(kRetSyms[i], expectedChapter, &val) == GRADO_STATE_VALUE_VALID
                   && val == 1);
        }
    }
}

/* -------------------------------------------------------------------------
 * TEST-SOFTLOCK (4934564613): Sequential CH-00->CH-01->CH-02->CH-03->CH-04->CH-05
 * exercising REAL compiled victory triggers (DefeatBoss, DefeatAll, CanUnitSeize+Seize,
 * Escape AREA) AND real Suspend/Resume SRAM round-trips with ALL 4 core axes retired
 * & Reva unrecruited!
 * ------------------------------------------------------------------------- */
static void RunTestSoftlockAndCarryover(void)
{
    u16 val = 0;
    struct Unit * amelia;

    /* 1. CH-00: retire Duessel & Natasha, defeat Boss Raider -> DefeatBoss runs EventScr_GradoCh00_Ending -> MNC2(CH-01). */
    ResetTestWorld(CHAPTER_L_PROLOGUE, 0);
    ResetTestSram();
    GradoCh00_InitOpeningState();
    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
    DisplayDefeatTalkForPid(GRADO_CHAR_NATASHA);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    /* While Boss Raider is alive, wait events must NOT clear CH-00. */
    RunChapterWaitEvents();
    EXPECT(sLastMnc2Chapter == -1);
    {
        struct Unit * raider = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
        EXPECT(raider != NULL);
        DisplayDefeatTalkForPid(GRADO_CHAR_BOSS_CH00_RAIDER);
        ClearUnit(raider);
    }
    RunChapterWaitEvents();
    EXPECT(sLastMnc2Chapter == CHAPTER_L_1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CLEAR, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_CASTLE_FRELIA].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 2. CH-01: Duessel & Natasha pre-retired, Reva unrecruited, Suspend/Resume round-trip,
     * then rout ALL enemies -> EVFLAG_DEFEAT_ALL -> DefeatAll runs EventScr_GradoCh01_Ending -> MNC2(CH-02). */
    ResetChapterOnly(CHAPTER_L_1, 0);
    GradoCh01_InitOpeningState();
    EXPECT(GradoCh01_IsDuesselActive() == 0);
    EXPECT(GradoCh01_IsNatashaActive() == 0);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    gActiveUnit = amelia;
    /* Enemies still alive -> DefeatAll must NOT fire! */
    RunChapterWaitEvents();
    EXPECT(!CheckFlag(EVFLAG_DEFEAT_ALL));
    EXPECT(sLastMnc2Chapter == -1);
    VerifySuspendResumePreservesFourRetirements(CHAPTER_L_1);
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    ClearAllRedUnits();
    RunChapterWaitEvents();
    EXPECT(CheckFlag(EVFLAG_DEFEAT_ALL));
    EXPECT(sLastMnc2Chapter == CHAPTER_L_2);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_CLEAR, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_IDE].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 3. CH-02: after CH-01 clear WITHOUT Reva -> Reva NOT fabricated; Amelia can still Seize (14,1)! */
    ResetChapterOnly(CHAPTER_L_2, 0);
    GradoCh02_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL && CanUnitSeize(amelia));
    EXPECT(!CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_DUESSEL)));
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
    ClearAllRedUnits();
    amelia->xPos = 14; amelia->yPos = 1;
    gActiveUnit = amelia;
    EXPECT(__wrap_GetAvailableTileEventCommand(14, 1) == TILE_COMMAND_SEIZE);
    RunCompiledEventScr(GetChapterEventDataPointer(CHAPTER_L_2)->endingSceneEvents);
    EXPECT(sLastMnc2Chapter == CHAPTER_L_3);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_CLEAR, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_BORGO_RIDGE].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 4. CH-03: retire Knoll & Cormag (all 4 core axes retired!), Suspend/Resume round-trip,
     * lethal Baldric withdrawal + rout remaining enemies -> DefeatAll runs EventScr_GradoCh03_Ending -> MNC2(CH-04). */
    ResetChapterOnly(CHAPTER_L_3, 0);
    GradoCh03_InitOpeningState();
    DisplayDefeatTalkForPid(GRADO_CHAR_KNOLL);
    DisplayDefeatTalkForPid(GRADO_CHAR_CORMAG);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_CORMAG) == false);
    GradoCh03_EnforcePreRetreat();
    VerifySuspendResumePreservesFourRetirements(CHAPTER_L_3);
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    /* While enemies remain alive, DefeatAll must NOT fire! */
    RunChapterWaitEvents();
    EXPECT(!CheckFlag(EVFLAG_DEFEAT_ALL));
    EXPECT(sLastMnc2Chapter == -1);
    /* Lethal hit withdraws Baldric via gDefeatTalkList, then rout remaining holdouts -> DefeatAll! */
    DisplayDefeatTalkForPid(GRADO_CHAR_BALDRIC);
    RunCompiledEventScr(EventScr_GradoCh03_BaldricWithdraw);
    ClearAllRedUnits();
    RunChapterWaitEvents();
    EXPECT(CheckFlag(EVFLAG_DEFEAT_ALL));
    EXPECT(sLastMnc2Chapter == CHAPTER_L_4);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_CLEAR, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_ZAHA_WOODS].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));

    /* 5. CH-04: ALL 4 core axes retired & 0 civilians saved, Suspend/Resume round-trip,
     * Amelia steps onto Escape tile (0,4) -> AREA(EventScr_GradoCh04_EscapeTile) sees
     * CountRemainingBlueUnits() == 0 -> CALL(EventScr_GradoCh04_Ending) -> MNC2(CH-05)! */
    ResetChapterOnly(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    VerifySuspendResumePreservesFourRetirements(CHAPTER_L_4);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    /* Ensure only Amelia remains deployed (all 4 core axes pre-retired) -> CountRemainingBlueUnits() == 1. */
    EXPECT(GradoCh04_CountRemainingBlueUnits() == 1);
    amelia->xPos = 0;
    amelia->yPos = 4;
    gActiveUnit = amelia;
    RunChapterWaitEvents();
    EXPECT(GradoCh04_CountRemainingBlueUnits() == 1); /* GradoCh04_RecordClear restores escaped Amelia for CH-05! */
    EXPECT((amelia->state & (US_DEAD | US_BIT16)) == 0);
    EXPECT(sLastMnc2Chapter == GRADO_CHAPTER_CH05);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(gGMData.nodes[NODE_SERAFEW].state == (GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED));
}

/* -------------------------------------------------------------------------
 * Regression (4936186191): CH-04 Amelia escapes first, then the last
 * remaining blue ally dies or retires (player phase, enemy phase, after
 * Rescue-carry + Suspend/Resume) -> native RunWaitEvents() completes the
 * chapter cleanly via EventScr_GradoCh04_Ending instead of ForceGameOver(),
 * while Amelia dying BEFORE escaping still triggers ForceGameOver().
 * ------------------------------------------------------------------------- */
static void RunTestCh04AmeliaEscapedThenLastAllyDefeated(void)
{
    struct Unit * amelia;
    struct Unit * duessel;
    struct Unit * cormag;
    struct Unit * natasha;
    struct Unit * knoll;
    struct Unit * rein;
    struct Unit * hagen;
    u16 val = 0;

    /* 1a. Player phase: Amelia escapes first, last remaining core ally Duessel retires. */
    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
    knoll = GetUnitFromCharId(GRADO_CHAR_KNOLL);
    EXPECT(amelia != NULL && duessel != NULL && cormag != NULL && natasha != NULL && knoll != NULL);
    cormag->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    natasha->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    knoll->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    EXPECT(CountAvailableBlueUnits() == 2);
    EXPECT(GradoCh04_CountRemainingBlueUnits() == 2);

    amelia->xPos = 0;
    amelia->yPos = 4;
    gActiveUnit = amelia;
    RunChapterWaitEvents();
    EXPECT(CheckFlag(EVFLAG_TMP(28)));
    EXPECT((amelia->state & US_BIT16) != 0 && (amelia->state & US_DEAD) == 0);
    EXPECT(CountAvailableBlueUnits() == 1);
    EXPECT(GradoCh04_IsEvacuationComplete() == 0);
    EXPECT(sLastMnc2Chapter == -1);

    /* Last ally Duessel is defeated/retires on player phase. */
    gPlaySt.faction = FACTION_BLUE;
    gActiveUnit = duessel;
    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
    duessel->curHP = 0;
    duessel->state |= US_DEAD;
    EXPECT(CountAvailableBlueUnits() == 0);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(GradoCh04_IsEvacuationComplete() == 1);
    EXPECT(CheckForWaitEvents() == 1);
    sAutoRunCalledEvents = 1;
    RunWaitEvents();
    sAutoRunCalledEvents = 0;

    EXPECT(sGameOverEventCalled == 0);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(CheckFlag(EVFLAG_WIN));
    EXPECT(sLastCalledEvent == (const u16 *)gGradoCh04Events.endingSceneEvents);
    EXPECT(sLastMnc2Chapter == GRADO_CHAPTER_CH05);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT((amelia->state & (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED | US_BIT16)) == 0);
    EXPECT((duessel->state & US_DEAD) != 0);
    EXPECT(GradoCh04_IsEvacuationComplete() == 0);

    /* 1b. Enemy phase: Amelia escapes first, last ordinary permadeath recruit Rein dies to Hagen. */
    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    GradoCh04_RecruitRein();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    rein = GetUnitFromCharId(GRADO_CHAR_REIN);
    hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
    GetUnitFromCharId(GRADO_CHAR_DUESSEL)->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    GetUnitFromCharId(GRADO_CHAR_CORMAG)->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    GetUnitFromCharId(GRADO_CHAR_KNOLL)->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    EXPECT(amelia != NULL && rein != NULL && hagen != NULL);
    EXPECT(CountAvailableBlueUnits() == 2);

    amelia->xPos = 0;
    amelia->yPos = 3;
    gActiveUnit = amelia;
    RunChapterWaitEvents();
    EXPECT(CheckFlag(EVFLAG_TMP(28)));
    EXPECT(CountAvailableBlueUnits() == 1);

    gPlaySt.faction = FACTION_RED;
    gActiveUnit = hagen;
    DisplayDefeatTalkForPid(GRADO_CHAR_REIN);
    rein->curHP = 0;
    rein->state |= US_DEAD;
    EXPECT(CountAvailableBlueUnits() == 0);
    EXPECT(CheckForWaitEvents() == 1);
    sAutoRunCalledEvents = 1;
    RunWaitEvents();
    sAutoRunCalledEvents = 0;

    EXPECT(sGameOverEventCalled == 0);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(CheckFlag(EVFLAG_WIN));
    EXPECT(sLastMnc2Chapter == GRADO_CHAPTER_CH05);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT((amelia->state & US_UNAVAILABLE) == 0);
    EXPECT((rein->state & US_DEAD) != 0);

    /* 1c. Rescue-carried Amelia escapes + real Suspend/Resume round-trip + last ally Natasha retires on Enemy Phase. */
    ResetTestWorld(CHAPTER_L_4, 0);
    ResetTestSram();
    GradoCh04_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
    GetUnitFromCharId(GRADO_CHAR_DUESSEL)->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    GetUnitFromCharId(GRADO_CHAR_KNOLL)->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    EXPECT(CountAvailableBlueUnits() == 3);

    cormag->state |= US_RESCUING;
    cormag->rescue = amelia->index;
    amelia->state |= US_RESCUED;
    cormag->xPos = 0;
    cormag->yPos = 5;
    gActiveUnit = cormag;
    RunChapterWaitEvents();
    EXPECT(CheckFlag(EVFLAG_TMP(28)));
    EXPECT((amelia->state & US_BIT16) != 0 && (cormag->state & US_BIT16) != 0);
    EXPECT(CountAvailableBlueUnits() == 1);

    gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
    WriteGameSave(SAVE_ID_GAME0);
    WriteSuspendSave(SAVE_ID_SUSPEND);
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
    }
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
    EXPECT(CheckFlag(EVFLAG_TMP(28)));
    EXPECT(amelia != NULL && (amelia->state & US_BIT16) != 0 && (amelia->state & US_DEAD) == 0);
    EXPECT(cormag != NULL && (cormag->state & US_BIT16) != 0 && (cormag->state & US_DEAD) == 0);
    EXPECT(natasha != NULL && CountAvailableBlueUnits() == 1);

    gPlaySt.faction = FACTION_RED;
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
    DisplayDefeatTalkForPid(GRADO_CHAR_NATASHA);
    natasha->curHP = 0;
    natasha->state |= US_DEAD;
    EXPECT(CountAvailableBlueUnits() == 0);
    sAutoRunCalledEvents = 1;
    RunWaitEvents();
    sAutoRunCalledEvents = 0;
    EXPECT(sGameOverEventCalled == 0);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(sLastMnc2Chapter == GRADO_CHAPTER_CH05);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT((amelia->state & US_UNAVAILABLE) == 0);
    EXPECT((cormag->state & US_UNAVAILABLE) == 0);

    /* 1d. Negative control: Amelia dying BEFORE escaping MUST still trigger ForceGameOver(). */
    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    {
        static const u8 kOthers[4] = {
            GRADO_CHAR_DUESSEL, GRADO_CHAR_CORMAG, GRADO_CHAR_NATASHA, GRADO_CHAR_KNOLL
        };
        int i;
        for (i = 0; i < 4; i++)
        {
            struct Unit * ally = GetUnitFromCharId(kOthers[i]);
            ally->xPos = 0;
            ally->yPos = 4;
            EXPECT(GradoCh04_ProcessEscapeTileUnit(ally) == 1);
        }
    }
    EXPECT(CountAvailableBlueUnits() == 1);
    EXPECT(!CheckFlag(EVFLAG_TMP(28)));
    DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
    amelia->curHP = 0;
    amelia->state |= US_DEAD;
    EXPECT(CountAvailableBlueUnits() == 0);
    EXPECT(GradoCh04_IsEvacuationComplete() == 0);
    sAutoRunCalledEvents = 1;
    RunWaitEvents();
    sAutoRunCalledEvents = 0;
    EXPECT(sGameOverEventCalled == 1);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(!CheckFlag(EVFLAG_WIN));
    EXPECT(sLastMnc2Chapter == -1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &val) != GRADO_STATE_VALUE_VALID || val == 0);
}

/* -------------------------------------------------------------------------
 * Regression (4936186278): CH-01 & CH-04 chapter-specific village map changes
 * (visit closure -> TERRAIN_VILLAGE_CLOSED, native AiPillageAction ->
 * TERRAIN_RUINS_REGULAR blocking subsequent gold/Reva recruitment, while
 * preserving CH-01 Village 2's non-Amelia-first -> Amelia-second path).
 * ------------------------------------------------------------------------- */
static void RunTestVillageMapChangesAndPillage(void)
{
    struct Unit * amelia;
    struct Unit * duessel;
    struct Unit * reva;
    u32 goldBefore;
    u16 val = 0;
    int id;

    /* 1. CH-01 map-change table contract + visit closure + Village 2 non-Amelia-first preservation. */
    ResetTestWorld(CHAPTER_L_1, 0);
    GradoCh01_InitOpeningState();
    EXPECT(GetChapterMapChangesPointer(CHAPTER_L_1) != NULL);
    EXPECT(GetMapChangeIdAt(5, 3) == 0);
    EXPECT(GetMapChangeIdAt(5, 4) == 2);
    EXPECT(GetMapChangeIdAt(11, 6) == 1);
    EXPECT(GetMapChangeIdAt(11, 7) == 3);
    EXPECT(GetMapChangeIdAt(2, 2) == -1);
    for (id = 0; id < 4; id++)
    {
        const struct MapChange * mc = GetMapChange(id);
        EXPECT(mc != NULL && IsMapChangeInBounds(mc));
    }

    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    EXPECT(amelia != NULL && duessel != NULL);

    /* Village 1 (5,4): Visit awards 1,000G via GIVEITEMTOMAIN popup once and closes terrain to TERRAIN_VILLAGE_CLOSED. */
    duessel->xPos = 5;
    duessel->yPos = 4;
    gActiveUnit = duessel;
    EXPECT(gBmMapTerrain[4][5] == TERRAIN_VILLAGE_REGULAR);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);
    goldBefore = gPlaySt.partyGoldAmount;
    sPopupGoldGotCount = 0;
    sLastPopupGold = 0;
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(5, 4);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    EXPECT(sPopupGoldGotCount == 1 && sLastPopupGold == 1000);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_V1, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(CheckFlag(EVFLAG_TMP(20)));
    EXPECT(IsMapChangeEnabled(2) == TRUE);
    EXPECT(gBmMapBaseTiles[4][5] == 0x0080);
    EXPECT(gBmMapTerrain[4][5] == TERRAIN_VILLAGE_CLOSED);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(5, 4);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    EXPECT(sPopupGoldGotCount == 1);

    /* Village 2 (11,7): non-Amelia visit grants 500G via GIVEITEMTOMAIN popup once and KEEPS (11,7) open for Amelia! */
    duessel->xPos = 11;
    duessel->yPos = 7;
    gActiveUnit = duessel;
    EXPECT(gBmMapTerrain[7][11] == TERRAIN_VILLAGE_REGULAR);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);
    goldBefore = gPlaySt.partyGoldAmount;
    sPopupGoldGotCount = 0;
    sLastPopupGold = 0;
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(11, 7);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
    EXPECT(sPopupGoldGotCount == 1 && sLastPopupGold == 500);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
    EXPECT(!CheckFlag(EVFLAG_TMP(21)));
    EXPECT(IsMapChangeEnabled(3) == FALSE);
    EXPECT(gBmMapBaseTiles[7][11] == 0x0DA0);
    EXPECT(gBmMapTerrain[7][11] == TERRAIN_VILLAGE_REGULAR);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);

    /* Amelia now visits Village 2 (11,7): recruits Reva (without doubling 500G or popup) and closes Village 2! */
    amelia->xPos = 11;
    amelia->yPos = 7;
    gActiveUnit = amelia;
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(11, 7);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
    EXPECT(sPopupGoldGotCount == 1);
    EXPECT(TestMsgWasDisplayed(GRADO_MSG_UI_NOTICE_SCN_CH01_TALK_REVA));
    reva = GetUnitFromCharId(GRADO_CHAR_REVA);
    EXPECT(reva != NULL && UNIT_FACTION(reva) == FACTION_BLUE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_REVA, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(CheckFlag(EVFLAG_TMP(21)));
    EXPECT(IsMapChangeEnabled(3) == TRUE);
    EXPECT(gBmMapBaseTiles[7][11] == 0x0080);
    EXPECT(gBmMapTerrain[7][11] == TERRAIN_VILLAGE_CLOSED);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);

    /* 2. CH-01 native Brigand AiPillageAction destroys V1 & V2 to TERRAIN_RUINS_REGULAR and blocks rewards/Reva. */
    ResetTestWorld(CHAPTER_L_1, 0);
    GradoCh01_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);

    /* Pillage V1 (5,4) via native AiPillageAction -> StartAvailableTileEvent(5,3) -> map change 0. */
    gAiDecision.xMove = 5;
    gAiDecision.yMove = 4;
    EXPECT(AiPillageAction(NULL) == 1);
    EXPECT(sPillagePopupCount == 1);
    EXPECT(sLastTileChangeId == 0);
    EXPECT(IsMapChangeEnabled(0) == TRUE);
    EXPECT(CheckFlag(EVFLAG_TMP(20)));
    EXPECT(gBmMapBaseTiles[4][5] == 0x0F20);
    EXPECT(gBmMapTerrain[4][5] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[3][5] == 0x0EA0 && gBmMapTerrain[3][5] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[2][5] == 0x0E20 && gBmMapTerrain[2][5] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[1][5] == 0x000C && gBmMapTerrain[1][5] == TERRAIN_PLAINS);
    duessel->xPos = 5;
    duessel->yPos = 4;
    gActiveUnit = duessel;
    goldBefore = gPlaySt.partyGoldAmount;
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(5, 4);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_V1, CHAPTER_L_1, &val) != GRADO_STATE_VALUE_VALID || val == 0);

    /* Pillage untouched V2 (11,7) via native AiPillageAction -> blocks BOTH 500G and Reva recruitment! */
    gAiDecision.xMove = 11;
    gAiDecision.yMove = 7;
    EXPECT(AiPillageAction(NULL) == 1);
    EXPECT(sPillagePopupCount == 2);
    EXPECT(sLastTileChangeId == 1);
    EXPECT(IsMapChangeEnabled(1) == TRUE);
    EXPECT(CheckFlag(EVFLAG_TMP(21)));
    EXPECT(gBmMapBaseTiles[7][11] == 0x0F20);
    EXPECT(gBmMapTerrain[7][11] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[6][11] == 0x0EA0 && gBmMapTerrain[6][11] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[5][11] == 0x0E20 && gBmMapTerrain[5][11] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[4][11] == 0x000C && gBmMapTerrain[4][11] == TERRAIN_PLAINS);
    amelia->xPos = 11;
    amelia->yPos = 7;
    gActiveUnit = amelia;
    goldBefore = gPlaySt.partyGoldAmount;
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(11, 7);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_V2, CHAPTER_L_1, &val) != GRADO_STATE_VALUE_VALID || val == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_REVA, CHAPTER_L_1, &val) != GRADO_STATE_VALUE_VALID || val == 0);

    /* Pillage V2 AFTER non-Amelia visit still destroys open V2 and prevents later Amelia recruitment! */
    ResetTestWorld(CHAPTER_L_1, 0);
    GradoCh01_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    duessel->xPos = 11;
    duessel->yPos = 7;
    gActiveUnit = duessel;
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(11, 7);
    sAutoRunCalledEvents = 0;
    EXPECT(gBmMapTerrain[7][11] == TERRAIN_VILLAGE_REGULAR && !CheckFlag(EVFLAG_TMP(21)));
    gAiDecision.xMove = 11;
    gAiDecision.yMove = 7;
    EXPECT(AiPillageAction(NULL) == 1);
    EXPECT(gBmMapTerrain[7][11] == TERRAIN_RUINS_REGULAR && CheckFlag(EVFLAG_TMP(21)));
    amelia->xPos = 11;
    amelia->yPos = 7;
    gActiveUnit = amelia;
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(11, 7);
    sAutoRunCalledEvents = 0;
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);

    /* 3. CH-04 map-change table + Village (9,5) visit/pillage + Chest (14,3) open. */
    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    EXPECT(GetChapterMapChangesPointer(CHAPTER_L_4) != NULL);
    EXPECT(GetMapChangeIdAt(9, 4) == 0);
    EXPECT(GetMapChangeIdAt(9, 5) == 1);
    EXPECT(GetMapChangeIdAt(14, 3) == 2);
    EXPECT(GetMapChangeIdAt(5, 10) == -1);
    for (id = 0; id < 3; id++)
    {
        const struct MapChange * mc = GetMapChange(id);
        EXPECT(mc != NULL && IsMapChangeInBounds(mc));
    }

    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 9;
    amelia->yPos = 5;
    gActiveUnit = amelia;
    EXPECT(gBmMapTerrain[5][9] == TERRAIN_VILLAGE_REGULAR);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);
    goldBefore = gPlaySt.partyGoldAmount;
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(9, 5);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_VILLAGE, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(IsMapChangeEnabled(1) == TRUE);
    EXPECT(gBmMapBaseTiles[5][9] == 0x0080 && gBmMapTerrain[5][9] == TERRAIN_VILLAGE_CLOSED);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);

    /* CH-04 Chest (14,3) turns to TERRAIN_CHEST_EMPTY when opened. */
    amelia->xPos = 14;
    amelia->yPos = 3;
    sAutoRunCalledEvents = 1;
    StartAvailableChestTileEvent(14, 3);
    sAutoRunCalledEvents = 0;
    EXPECT(IsMapChangeEnabled(2) == TRUE);
    EXPECT(gBmMapBaseTiles[3][14] == 0x0004 && gBmMapTerrain[3][14] == TERRAIN_CHEST_EMPTY);

    /* CH-04 native AiPillageAction on Village (9,5) turns (9,5) to TERRAIN_RUINS_REGULAR and blocks 1,000G. */
    ResetTestWorld(CHAPTER_L_4, 0);
    GradoCh04_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    gAiDecision.xMove = 9;
    gAiDecision.yMove = 5;
    EXPECT(AiPillageAction(NULL) == 1);
    EXPECT(sLastTileChangeId == 0);
    EXPECT(IsMapChangeEnabled(0) == TRUE);
    EXPECT(CheckFlag(EVFLAG_TMP(21)));
    EXPECT(gBmMapBaseTiles[5][9] == 0x0F20 && gBmMapTerrain[5][9] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[4][9] == 0x0EA0 && gBmMapTerrain[4][9] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[3][9] == 0x0E20 && gBmMapTerrain[3][9] == TERRAIN_RUINS_REGULAR);
    EXPECT(gBmMapBaseTiles[2][9] == 0x000C && gBmMapTerrain[2][9] == TERRAIN_PLAINS);
    amelia->xPos = 9;
    amelia->yPos = 5;
    gActiveUnit = amelia;
    goldBefore = gPlaySt.partyGoldAmount;
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    sAutoRunCalledEvents = 1;
    StartAvailableTileEvent(9, 5);
    sAutoRunCalledEvents = 0;
    EXPECT(gPlaySt.partyGoldAmount == goldBefore);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_VILLAGE, CHAPTER_L_4, &val) != GRADO_STATE_VALUE_VALID || val == 0);
}

static int CountRedBySpec(u8 pid, u8 classId, u8 level)
{
    int i;
    int count = 0;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
            continue;
        if (pid != 0 && u->pCharacterData->number != pid)
            continue;
        if (classId != 0 && (u->pClassData == NULL || u->pClassData->number != classId))
            continue;
        if (level != 0 && u->level != level)
            continue;
        count++;
    }
    return count;
}

static int HasRedUnitAt(s8 x, s8 y, u8 pid, u8 classId, u8 level)
{
    int i;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
            continue;
        if (u->xPos == x && u->yPos == y
            && u->pCharacterData->number == pid
            && u->pClassData != NULL && u->pClassData->number == classId
            && u->level == level)
            return 1;
    }
    return 0;
}

/* -------------------------------------------------------------------------
 * Regression (4936186342): Difficulty-parameterized (Easy, Normal, Hard,
 * Hard+Tutorial) CH-04 reinforcement schedule driven through real compiled
 * sGradoCh04TurnEvents bytecode, asserting exact spawned units, classes,
 * levels, coordinates, and idempotent replay suppression for Waves 1 & 2.
 * ------------------------------------------------------------------------- */
static void RunTestCh04ReinforcementsAllDifficulties(void)
{
    static const struct {
        u8 controller;
        u8 stateBits;
        int isEasy;
        int isHard;
        int initRedCount;
        int initMogalls;
        u8 hagenLevel;
        int t3Delta;
        int t4Delta;
        int t5Delta;
        int t7Delta;
        u8 r1Level;
        int totalGargoyles;
        int totalMercenaries;
    } kCases[] = {
        { 0, 0,                                   1, 0, 8, 0, 8, 0, 2, 0, 0, 5, 0, 0 },
        { 0, PLAY_FLAG_TUTORIAL,                  1, 0, 8, 0, 8, 0, 2, 0, 0, 5, 0, 0 },
        { 1, 0,                                   0, 0, 9, 1, 9, 2, 2, 2, 2, 5, 0, 0 },
        { 1, PLAY_FLAG_TUTORIAL,                  0, 0, 9, 1, 9, 2, 2, 2, 2, 5, 0, 0 },
        { 1, PLAY_FLAG_HARD,                      0, 1, 9, 1, 9, 3, 3, 3, 3, 6, 3, 1 },
        { 0, PLAY_FLAG_HARD,                      0, 1, 9, 1, 9, 3, 3, 3, 3, 6, 3, 1 },
    };
    int ci;

    for (ci = 0; ci < (int)(sizeof(kCases) / sizeof(kCases[0])); ci++)
    {
        struct Unit * hagen;
        int redCount;
        u16 val = 0;

        ResetTestWorld(CHAPTER_L_4, kCases[ci].stateBits);
        gPlaySt.config.controller = kCases[ci].controller;
        EXPECT(Grado_IsEasyMode() == kCases[ci].isEasy);
        EXPECT(Grado_IsHardMode() == kCases[ci].isHard);
        GradoCh04_InitOpeningState();

        EXPECT(CountFactionUnits(FACTION_RED, 0) == kCases[ci].initRedCount);
        EXPECT(CountRedBySpec(GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_MOGALL, 0) == kCases[ci].initMogalls);
        hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
        EXPECT(hagen != NULL && hagen->level == kCases[ci].hagenLevel);
        EXPECT(hagen->ai1 == AI_A_03 && hagen->ai2 == AI_B_03);

        /* Turn 1 (Blue & Red): no scheduled spawns. */
        RunChapterTurnEvents(1, FACTION_BLUE);
        RunChapterTurnEvents(1, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == kCases[ci].initRedCount);

        /* Turn 2 Blue: warns iff Turn 3 Red will spawn (Normal/Hard yes; Easy no because R1 moves to Turn 4). */
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(2, FACTION_BLUE);
        val = 0;
        GradoState_ReadSymbol(GRADO_FLAG_CH04_WARN, CHAPTER_L_4, &val);
        if (kCases[ci].isEasy)
        {
            EXPECT(val == 0);
            EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_REINFORCE_WARN));
        }
        else
        {
            EXPECT(val == 1);
            EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_REINFORCE_WARN));
        }
        RunChapterTurnEvents(2, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == kCases[ci].initRedCount);

        /* Turn 3 Blue: Easy warns right before Turn 4 R1; Normal/Hard already warned on Turn 2. */
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(3, FACTION_BLUE);
        val = 0;
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_WARN, CHAPTER_L_4, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        if (kCases[ci].isEasy)
            EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_REINFORCE_WARN));
        else
            EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_REINFORCE_WARN));

        /* Turn 3 Red: Hagen aggro + Wave 1 (0 Easy, 2 Normal, 3 Hard with Gargoyle). */
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(3, FACTION_RED);
        EXPECT(hagen->ai1 == AI_A_00 && hagen->ai2 == AI_B_00);
        EXPECT(CheckFlag(EVFLAG_TMP(15)));
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount + kCases[ci].t3Delta);
        if (kCases[ci].isEasy)
        {
            EXPECT(!CheckFlag(EVFLAG_TMP(22)));
        }
        else
        {
            EXPECT(CheckFlag(EVFLAG_TMP(22)));
            EXPECT(HasRedUnitAt(17, 6, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, kCases[ci].r1Level));
            EXPECT(HasRedUnitAt(17, 7, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, kCases[ci].r1Level));
            EXPECT(HasRedUnitAt(17, 5, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_GARGOYLE, 6) == kCases[ci].isHard);
        }
        /* Turn 3 replay suppression (via Turn event AND direct hook). */
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(3, FACTION_RED);
        GradoCh04_SpawnReinforceWave1(3);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount);

        /* Turn 4 Red: Easy spawns its single R1 wave (no R2); Normal/Hard spawn R2 at granary (9,0). */
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(4, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount + kCases[ci].t4Delta);
        if (kCases[ci].isEasy)
        {
            EXPECT(CheckFlag(EVFLAG_TMP(22)));
            EXPECT(!CheckFlag(EVFLAG_TMP(25)));
            EXPECT(HasRedUnitAt(17, 6, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 5));
            EXPECT(HasRedUnitAt(17, 7, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 5));
            EXPECT(!HasRedUnitAt(9, 0, GRADO_CHAR_CH04_GUARD_TROOP, CLASS_FIGHTER, 0));
        }
        else if (kCases[ci].isHard)
        {
            EXPECT(CheckFlag(EVFLAG_TMP(25)));
            EXPECT(HasRedUnitAt(9, 0, GRADO_CHAR_CH04_GUARD_TROOP, CLASS_FIGHTER, 7));
            EXPECT(HasRedUnitAt(10, 0, GRADO_CHAR_CH04_GUARD_TROOP, CLASS_ARCHER, 6));
            EXPECT(HasRedUnitAt(8, 0, GRADO_CHAR_CH04_GUARD_TROOP, CLASS_MERCENARY, 7));
        }
        else
        {
            EXPECT(CheckFlag(EVFLAG_TMP(25)));
            EXPECT(HasRedUnitAt(9, 0, GRADO_CHAR_CH04_GUARD_TROOP, CLASS_FIGHTER, 6));
            EXPECT(HasRedUnitAt(10, 0, GRADO_CHAR_CH04_GUARD_TROOP, CLASS_ARCHER, 5));
            EXPECT(CountRedBySpec(GRADO_CHAR_CH04_GUARD_TROOP, CLASS_MERCENARY, 0) == 1); /* Only opening Merc at (10,2). */
        }
        /* Turn 4 replay suppression (via Turn event AND direct hooks). */
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(4, FACTION_RED);
        GradoCh04_SpawnReinforceWave1(4);
        GradoCh04_SpawnReinforceWave2();
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount);

        /* Advance T3 chasm spawns west so T5 exact coordinates (17,5..7) are free to verify. */
        {
            int ri;
            for (ri = FACTION_RED + 1; ri < FACTION_PURPLE; ri++)
            {
                struct Unit * ru = GetUnit(ri);
                if (UNIT_IS_VALID(ru) && ru->xPos == 17)
                    ru->xPos = 13;
            }
        }

        /* Turn 5 Red: Wave 1 (0 Easy, 2 Normal, 3 Hard). */
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(5, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount + kCases[ci].t5Delta);
        if (kCases[ci].isEasy)
        {
            EXPECT(!CheckFlag(EVFLAG_TMP(23)));
        }
        else
        {
            EXPECT(CheckFlag(EVFLAG_TMP(23)));
            EXPECT(HasRedUnitAt(17, 6, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, kCases[ci].r1Level));
            EXPECT(HasRedUnitAt(17, 7, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, kCases[ci].r1Level));
            EXPECT(HasRedUnitAt(17, 5, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_GARGOYLE, 6) == kCases[ci].isHard);
        }
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(5, FACTION_RED);
        GradoCh04_SpawnReinforceWave1(5);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount);

        /* Turn 6 Red: no scheduled spawn. */
        RunChapterTurnEvents(6, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount);

        /* Turn 7 Red: Wave 1 with (17,5..7) still occupied -> safe non-overlapping spawn + replay suppression! */
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(7, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount + kCases[ci].t7Delta);
        EXPECT(CheckFlag(EVFLAG_TMP(24)) == (kCases[ci].isEasy ? 0 : 1));
        redCount = CountFactionUnits(FACTION_RED, 0);
        RunChapterTurnEvents(7, FACTION_RED);
        GradoCh04_SpawnReinforceWave1(7);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount);

        /* Turn 8 Red: finite schedule exhausted -> 0 spawns. */
        RunChapterTurnEvents(8, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redCount);

        /* Exact cumulative composition across all waves for this difficulty! */
        EXPECT(CountFactionUnits(FACTION_RED, 0)
            == kCases[ci].initRedCount + kCases[ci].t3Delta + kCases[ci].t4Delta
               + kCases[ci].t5Delta + kCases[ci].t7Delta);
        EXPECT(CountRedBySpec(GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_GARGOYLE, 6) == kCases[ci].totalGargoyles);
        EXPECT(CountRedBySpec(GRADO_CHAR_CH04_GUARD_TROOP, CLASS_MERCENARY, 7) == kCases[ci].totalMercenaries);
    }
}

/* -------------------------------------------------------------------------
 * Round-3 review regressions (6360199357):
 *   1. 4936799965: Hagen spawns as CLASS_FIGHTER with aligned Fighter personal
 *      bases & ITYPE_AXE rank yielding exact authored 36/12/7/7/3/5/1/Con 15.
 *   2. 4936800044: All 4 CH-04 civilians (F2 + M2) calculate personal bases
 *      against their actual deployed class, yielding effective 16/0/0/4/5/1/1
 *      and Con == 5 <= Rein Aid (6) so Rein can Rescue both female AND male
 *      civilians (CIV-01..04).
 *   3. 4936800127: During CH-01 Village 2 Visit while Amelia still carries
 *      US_HIDDEN, Grado_LoadUnitsSafe reserves gActiveUnit's tile (11,7) so
 *      Reva never overlaps Amelia once Amelia becomes visible again.
 *   4. 4936800228: CH-04 unladen (or blue-carrying-blue) non-final blue escape
 *      sets slot C == 0 and suppresses GRADO_MSG_SCN_CH04_EVAC_SAFE; notice
 *      appears ONLY when civilian evacuation count increases (slot C == 1),
 *      while final player exit preserves slot C == 2 -> EventScr_GradoCh04_Ending.
 * ------------------------------------------------------------------------- */
static void RunTestRound3ReviewRegressions(void)
{
    /* 1 & 2. Hagen effective stats & CH-04 civilian Con == 5 <= Rein Aid (6). */
    {
        struct Unit * hagen;
        struct Unit * rein;
        static const struct {
            u8 pid;
            u8 expectedClass;
        } kCivs[4] = {
            { GRADO_CHAR_CH04_CIV_01, CLASS_CIVILIAN_F2 },
            { GRADO_CHAR_CH04_CIV_02, CLASS_CIVILIAN_M2 },
            { GRADO_CHAR_CH04_CIV_03, CLASS_CIVILIAN_F2 },
            { GRADO_CHAR_CH04_CIV_04, CLASS_CIVILIAN_M2 },
        };
        int i;

        ResetTestWorld(CHAPTER_L_4, 0);
        GradoCh04_InitOpeningState();

        hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
        EXPECT(hagen != NULL);
        EXPECT(hagen->pCharacterData->defaultClass == CLASS_FIGHTER);
        EXPECT(hagen->pClassData->number == CLASS_FIGHTER);
        EXPECT(hagen->level == 9);
        EXPECT(hagen->maxHP == 36);
        EXPECT(hagen->pow == 12);
        EXPECT(hagen->skl == 7);
        EXPECT(hagen->spd == 7);
        EXPECT(hagen->lck == 3);
        EXPECT(hagen->def == 5);
        EXPECT(hagen->res == 1);
        EXPECT(UNIT_CON(hagen) == 15);
        EXPECT(hagen->pCharacterData->baseRanks[ITYPE_AXE] == WPN_EXP_C);
        EXPECT(hagen->ranks[ITYPE_AXE] == WPN_EXP_C);
        EXPECT(hagen->items[0] == ITEM_AXE_STEEL);
        EXPECT(hagen->items[1] == ITEM_AXE_HANDAXE);

        GradoCh04_RecruitRein();
        rein = GetUnitFromCharId(GRADO_CHAR_REIN);
        EXPECT(rein != NULL && rein->pClassData->number == CLASS_THIEF);
        EXPECT(UNIT_CON(rein) == 7);
        EXPECT(GetUnitAid(rein) == 6);

        for (i = 0; i < 4; i++)
        {
            struct Unit * civ = GetUnitFromCharId(kCivs[i].pid);
            EXPECT(civ != NULL);
            EXPECT(civ->pCharacterData->defaultClass == kCivs[i].expectedClass);
            EXPECT(civ->pClassData->number == kCivs[i].expectedClass);
            EXPECT(civ->maxHP == 16);
            EXPECT(civ->pow == 0);
            EXPECT(civ->skl == 0);
            EXPECT(civ->spd == 4);
            EXPECT(civ->lck == 5);
            EXPECT(civ->def == 1);
            EXPECT(civ->res == 1);
            EXPECT(UNIT_CON(civ) == 5);
            EXPECT(UNIT_CON(civ) <= GetUnitAid(rein));
            EXPECT(CanUnitRescue(rein, civ) == TRUE);
        }
    }

    /* 3. CH-01 Village 2 Visit with active visitor Amelia carrying US_HIDDEN:
     *    Reva MUST spawn on an adjacent free walkable tile, NEVER at (11,7)! */
    {
        struct Unit * amelia;
        struct Unit * duessel;
        struct Unit * reva;
        int dist;

        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        amelia->xPos = 11;
        amelia->yPos = 7;
        amelia->state |= US_HIDDEN; /* Exact FE8 state during ActionVisitAndSeize! */
        gActiveUnit = amelia;

        sAutoRunCalledEvents = 1;
        StartAvailableTileEvent(11, 7);
        sAutoRunCalledEvents = 0;

        reva = GetUnitFromCharId(GRADO_CHAR_REVA);
        EXPECT(reva != NULL && UNIT_FACTION(reva) == FACTION_BLUE);
        EXPECT(!(reva->xPos == 11 && reva->yPos == 7));
        dist = (reva->xPos > 11 ? reva->xPos - 11 : 11 - reva->xPos)
             + (reva->yPos > 7 ? reva->yPos - 7 : 7 - reva->yPos);
        EXPECT(dist == 1);
        EXPECT(gBmMapTerrain[reva->yPos][reva->xPos] != TERRAIN_NONE);
        amelia->state &= ~US_HIDDEN;
        EXPECT(!(amelia->xPos == reva->xPos && amelia->yPos == reva->yPos));

        /* Also verify when first neighbor (10,7) is occupied while Amelia is US_HIDDEN on (11,7). */
        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        EXPECT(amelia != NULL && duessel != NULL);
        duessel->xPos = 10;
        duessel->yPos = 7;
        amelia->xPos = 11;
        amelia->yPos = 7;
        amelia->state |= US_HIDDEN;
        gActiveUnit = amelia;

        sAutoRunCalledEvents = 1;
        StartAvailableTileEvent(11, 7);
        sAutoRunCalledEvents = 0;

        reva = GetUnitFromCharId(GRADO_CHAR_REVA);
        EXPECT(reva != NULL);
        EXPECT(!(reva->xPos == 11 && reva->yPos == 7));
        EXPECT(!(reva->xPos == 10 && reva->yPos == 7));
        dist = (reva->xPos > 11 ? reva->xPos - 11 : 11 - reva->xPos)
             + (reva->yPos > 7 ? reva->yPos - 7 : 7 - reva->yPos);
        EXPECT(dist == 1);
    }

    /* 4. CH-04 Escape tile notice gating (4936800228):
     *    - Unladen blue escape (allies remain) -> slot C == 0, NO EVAC_SAFE notice!
     *    - Blue carrying another BLUE ally (allies remain) -> slot C == 0, NO EVAC_SAFE notice!
     *    - Blue carrying rescued civilian (allies remain) -> slot C == 1, SHOWS EVAC_SAFE notice!
     *    - Green civilian escaping (allies remain) -> slot C == 1, SHOWS EVAC_SAFE notice!
     *    - Final player exit -> triggers EventScr_GradoCh04_Ending (MNC2 CHAPTER_L_5) without bogus notice! */
    {
        struct Unit * amelia;
        struct Unit * duessel;
        struct Unit * cormag;
        struct Unit * knoll;
        struct Unit * natasha;
        struct Unit * rein;
        struct Unit * civ1;
        struct Unit * civ2;
        u16 evacCount = 0;
        u16 cleared = 0;

        ResetTestWorld(CHAPTER_L_4, 0);
        GradoCh04_InitOpeningState();
        GradoCh04_RecruitRein();

        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        knoll = GetUnitFromCharId(GRADO_CHAR_KNOLL);
        natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
        rein = GetUnitFromCharId(GRADO_CHAR_REIN);
        civ1 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01);
        civ2 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_02);
        EXPECT(amelia && duessel && cormag && knoll && natasha && rein && civ1 && civ2);

        /* 4a. Unladen blue unit (Duessel) escapes while allies remain -> NO notice, NO ending! */
        sDisplayedMsgCount = 0;
        duessel->xPos = 0;
        duessel->yPos = 3;
        gActiveUnit = duessel;
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT((duessel->state & US_BIT16) != 0 && (duessel->state & US_DEAD) == 0);
        EXPECT(sLastMnc2Chapter == -1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) != GRADO_STATE_VALUE_VALID || evacCount == 0);

        /* 4b. Blue carrying another BLUE ally (Cormag carrying Knoll) -> NO notice, NO ending! */
        sDisplayedMsgCount = 0;
        cormag->state |= US_RESCUING;
        cormag->rescue = knoll->index;
        knoll->state |= US_RESCUED;
        cormag->xPos = 0;
        cormag->yPos = 4;
        gActiveUnit = cormag;
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT((cormag->state & US_BIT16) != 0 && (knoll->state & US_BIT16) != 0);
        EXPECT(sLastMnc2Chapter == -1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) != GRADO_STATE_VALUE_VALID || evacCount == 0);

        /* 4c. Blue carrying rescued civilian CIV-02 (Rein carrying CIV-02) -> SHOWS EVAC_SAFE notice! */
        sDisplayedMsgCount = 0;
        rein->state |= US_RESCUING;
        rein->rescue = civ2->index;
        civ2->state |= US_RESCUED;
        rein->xPos = 0;
        rein->yPos = 5;
        gActiveUnit = rein;
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 1);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT(civ2->pCharacterData == NULL);
        EXPECT(sLastMnc2Chapter == -1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) == GRADO_STATE_VALUE_VALID && evacCount == 1);

        /* 4d. Green civilian CIV-01 escapes on (0,3) while allies remain -> SHOWS EVAC_SAFE notice! */
        sDisplayedMsgCount = 0;
        civ1->xPos = 0;
        civ1->yPos = 3;
        gActiveUnit = civ1;
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 1);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT(civ1->pCharacterData == NULL);
        EXPECT(sLastMnc2Chapter == -1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) == GRADO_STATE_VALUE_VALID && evacCount == 2);

        /* 4e. Unladen Natasha escapes (Amelia still on map) -> NO notice; final Amelia exit -> triggers ending! */
        sDisplayedMsgCount = 0;
        natasha->xPos = 0;
        natasha->yPos = 4;
        gActiveUnit = natasha;
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT(sLastMnc2Chapter == -1);
        EXPECT(GradoCh04_CountRemainingBlueUnits() == 1);

        sDisplayedMsgCount = 0;
        amelia->xPos = 0;
        amelia->yPos = 4;
        gActiveUnit = amelia;
        RunChapterWaitEvents();
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_MID));
        EXPECT(sLastMnc2Chapter == GRADO_CHAPTER_CH05);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, &cleared) == GRADO_STATE_VALUE_VALID && cleared == 1);
    }
}

/* -------------------------------------------------------------------------
 * Round-4 review regressions (6361447418):
 *   1. 4937880134: Autonomous CH-04 civilian escape via providers/cp_perform.c::AiEscapeAction
 *      queues EVFLAG_TMP(29) when recording a new rescue so post-action AREA processing
 *      displays GRADO_MSG_SCN_CH04_EVAC_SAFE once (even after GradoNative_AiEscapeAction
 *      clears gActiveUnit->pCharacterData) and clears EVFLAG_TMP(29) so subsequent
 *      events/unladen blue escapes do not re-trigger the notice.
 *   2. 4937880201: Exact CH-03 returned-wyvern counts (0, 1, 2, 3) across every
 *      casualty path (Kahn fallen, 1/2/3 surviving squad members), repeated activation
 *      idempotency, ending tier selection (LOW for 0..1, HIGH for 2..3), and BOTH
 *      Normal + Suspend SRAM save/reload round-trips.
 *   3. 4937880248: Grado_IsTileWalkableForSpawn consults the spawning class's actual
 *      movement-cost table (with a safe fallback rejecting TERRAIN_THICKET/peaks/walls/
 *      water/cliffs when pMovCostTable is NULL); on Hard CH-03 with (6,0) and (5,0)
 *      occupied on the real committed CH03.mar map, the reinforcement CLASS_ARCHER
 *      is placed on a walkable tile (NOT (6,1) TERRAIN_THICKET!).
 * ------------------------------------------------------------------------- */
static void RunTestRound4ReviewRegressions(void)
{
    /* 1. 4937880134: AiEscapeAction -> post-action AREA displays EVAC_SAFE once and clears. */
    {
        struct Unit * civ1;
        struct Unit * duessel;
        struct Unit * rein;
        u16 evacCount = 0;

        ResetTestWorld(CHAPTER_L_4, 0);
        GradoCh04_InitOpeningState();
        civ1 = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        rein = GetUnitFromCharId(GRADO_CHAR_REIN);
        EXPECT(civ1 != NULL && duessel != NULL && rein != NULL);
        EXPECT(UNIT_FACTION(civ1) == FACTION_GREEN && UNIT_FACTION(rein) == FACTION_GREEN);

        /* While movement animation is active (MuExistsActive() == TRUE), nothing is recorded yet. */
        civ1->xPos = 0;
        civ1->yPos = 3;
        gActiveUnit = civ1;
        sTestMuActive = 1;
        EXPECT(AiEscapeAction(NULL) == 0);
        EXPECT(civ1->pCharacterData != NULL);
        EXPECT(!CheckFlag(EVFLAG_TMP(29)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) == GRADO_STATE_VALUE_VALID && evacCount == 0);

        /* Once movement finishes, AiEscapeAction records CIV-01, sets EVFLAG_TMP(29), and clears pCharacterData. */
        sTestMuActive = 0;
        sDisplayedMsgCount = 0;
        EXPECT(AiEscapeAction(NULL) == 1);
        EXPECT(civ1->pCharacterData == NULL);
        EXPECT(CheckFlag(EVFLAG_TMP(29)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) == GRADO_STATE_VALUE_VALID && evacCount == 1);

        /* Post-action AREA processing (matching CpPerform -> RunPotentialWaitEvents -> EvCheck0B_AREA)
         * sees gActiveUnit at (0,3) with pCharacterData == NULL, displays EVAC_SAFE once, and clears EVFLAG_TMP(29). */
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 1);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT(!CheckFlag(EVFLAG_TMP(29)));
        EXPECT(sLastMnc2Chapter == -1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) == GRADO_STATE_VALUE_VALID && evacCount == 1);

        /* Re-running post-action wait events and an unladen blue escape must NOT replay EVAC_SAFE! */
        sDisplayedMsgCount = 0;
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));

        duessel->xPos = 0;
        duessel->yPos = 3;
        gActiveUnit = duessel;
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT(!CheckFlag(EVFLAG_TMP(29)));

        /* Negative control: duplicate civilian PID or non-civilian green unit (unrecruited Rein)
         * must NOT queue EVFLAG_TMP(29) or display EVAC_SAFE. */
        EXPECT(GradoCh04_RecordAutonomousCivilianEscape(GRADO_CHAR_CH04_CIV_01) == 0);
        EXPECT(!CheckFlag(EVFLAG_TMP(29)));

        sDisplayedMsgCount = 0;
        rein->xPos = 0;
        rein->yPos = 4;
        gActiveUnit = rein;
        EXPECT(AiEscapeAction(NULL) == 1);
        EXPECT(rein->pCharacterData == NULL);
        EXPECT(!CheckFlag(EVFLAG_TMP(29)));
        RunChapterWaitEvents();
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_EVAC_SAFE));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacCount) == GRADO_STATE_VALUE_VALID && evacCount == 1);
    }

    /* 2. 4937880201: Exact CH-03 returned-wyvern count assertions (0, 1, 2, 3), repeated
     *    activation idempotency, ending tier, and Normal + Suspend SRAM save/reload! */
    {
        static const struct {
            int killKahn;
            int kahnMarkDeadOnly;
            int waverersToKill;
            u16 expectedKept;
            int expectBaldricGone;
            u16 expectedEndMsg;
        } kCases[] = {
            /* Kahn cleared from map while both waverers survive -> exact 0 (X3/X4 stay red, Baldric stays). */
            { 1, 0, 0, 0, 0, GRADO_MSG_SCN_CH03_END_01_LOW },
            /* Kahn marked US_DEAD while 1 waverer fell -> exact 0. */
            { 1, 1, 1, 0, 0, GRADO_MSG_SCN_CH03_END_01_LOW },
            /* Kahn alive, both waverers fallen -> exact 1 (LOW ending). */
            { 0, 0, 2, 1, 1, GRADO_MSG_SCN_CH03_END_01_LOW },
            /* Kahn alive, 1 waverer alive + 1 fallen -> exact 2 (HIGH ending). */
            { 0, 0, 1, 2, 1, GRADO_MSG_SCN_CH03_END_01_HIGH },
            /* All 3 intact (Kahn + X3 + X4) -> exact 3 (HIGH ending). */
            { 0, 0, 0, 3, 1, GRADO_MSG_SCN_CH03_END_01_HIGH },
        };
        int ci;

        for (ci = 0; ci < (int)(sizeof(kCases) / sizeof(kCases[0])); ci++)
        {
            struct Unit * amelia;
            struct Unit * kahn;
            struct GradoStateLoadDiagnostic diag;
            int holdoutsBefore;
            int killed = 0;
            int ri;
            int switched;
            u16 val = 0;

            ResetTestWorld(CHAPTER_L_3, 0);
            ResetTestSram();
            GradoCh03_InitOpeningState();

            holdoutsBefore = CountFactionUnits(FACTION_RED, GRADO_CHAR_CH03_HOLDOUT_WYVERN);
            EXPECT(holdoutsBefore == 3);
            EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_CH03_WAVERING_WYVERN) == 2);
            EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_NPC_CH03_KAHN) == 1);

            kahn = GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN);
            EXPECT(kahn != NULL);
            if (kCases[ci].killKahn)
            {
                if (kCases[ci].kahnMarkDeadOnly)
                {
                    kahn->curHP = 0;
                    kahn->state |= US_DEAD;
                }
                else
                {
                    ClearUnit(kahn);
                }
            }

            for (ri = FACTION_RED + 1; ri < FACTION_PURPLE && killed < kCases[ci].waverersToKill; ri++)
            {
                struct Unit * u = GetUnit(ri);
                if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
                    continue;
                if (u->pCharacterData->number == GRADO_CHAR_CH03_WAVERING_WYVERN)
                {
                    if (killed == 0)
                    {
                        u->curHP = 0;
                        u->state |= US_DEAD;
                    }
                    else
                    {
                        ClearUnit(u);
                    }
                    killed++;
                }
            }
            EXPECT(killed == kCases[ci].waverersToKill);

            /* Drive the real Banner (8,2) AREA event bytecode for this casualty state. */
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            EXPECT(amelia != NULL);
            amelia->xPos = 8;
            amelia->yPos = 2;
            gActiveUnit = amelia;
            sDisplayedMsgCount = 0;
            RunChapterWaitEvents();

            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == kCases[ci].expectedKept);
            EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_CH03_HOLDOUT_WYVERN) == holdoutsBefore);

            if (kCases[ci].expectBaldricGone)
            {
                EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE));
                EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_KAHN_FALLEN));
                EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL);
                EXPECT(GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN) == NULL);
                EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_CH03_WAVERING_WYVERN) == 0);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            }
            else
            {
                EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_KAHN_FALLEN));
                EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE));
                EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) != NULL);
                EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_CH03_WAVERING_WYVERN) == 2 - kCases[ci].waverersToKill);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) != GRADO_STATE_VALUE_VALID || val == 0);
            }

            /* Repeated activation idempotency (e.g. Talk + Banner or repeat calls) preserves exact count! */
            switched = GradoCh03_ApplyFactionSwitch();
            EXPECT(switched == (int)kCases[ci].expectedKept);
            EXPECT(gEventSlots[EVT_SLOT_C] == kCases[ci].expectedKept);
            switched = GradoCh03_ApplyFactionSwitch();
            EXPECT(switched == (int)kCases[ci].expectedKept);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == kCases[ci].expectedKept);

            /* Suspend SRAM save/reload (mid-chapter) preserves BOTH chapter-scoped FACTION == 1
             * and permanent GRADO_FLAG_CH03_WYVERN_KEPT == 0/1/2/3, plus post-resume idempotency! */
            gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
            WriteGameSave(SAVE_ID_GAME0);
            WriteSuspendSave(SAVE_ID_SUSPEND);
            memset(&gPlaySt, 0, sizeof(gPlaySt));
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
            InitUnits();
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == kCases[ci].expectedKept);
            EXPECT(GradoCh03_ApplyFactionSwitch() == (int)kCases[ci].expectedKept);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == kCases[ci].expectedKept);

            /* Ending script selects exact HIGH (>=2) vs LOW (0..1) dialogue after Suspend/Resume! */
            sDisplayedMsgCount = 0;
            RunCompiledEventScr(gGradoCh03Events.endingSceneEvents);
            EXPECT(TestMsgWasDisplayed(kCases[ci].expectedEndMsg));
            EXPECT(sLastMnc2Chapter == CHAPTER_L_4);

            /* Normal SRAM save/reload (post-chapter) preserves permanent WYVERN_KEPT == 0/1/2/3,
             * CLEAR == 1, OMEN == 1, and BALDRIC_GONE == expectBaldricGone across chapter boundary! */
            gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
            WriteGameSave(SAVE_ID_GAME0);
            memset(&gPlaySt, 0, sizeof(gPlaySt));
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_CLEAR, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_OMEN, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == kCases[ci].expectedKept);
            if (kCases[ci].expectBaldricGone)
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            else
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, &val) != GRADO_STATE_VALUE_VALID || val == 0);
        }
    }

    /* 3. 4937880248: Occupied (6,0) + (5,0) Hard CH-03 reinforcement archer regression on real CH03.mar. */
    {
        struct Unit * amelia;
        struct Unit * duessel;
        struct Unit * cormag;
        struct Unit * spawnedArcher = NULL;
        const struct ClassData * archerCls = GetClassData(CLASS_ARCHER);
        const struct ClassData * wyvernCls = GetClassData(CLASS_WYVERN_RIDER);
        const struct ClassData * eggCls = GetClassData(CLASS_GORGONEGG);
        int archersBefore;
        int ri;

        ResetTestWorld(CHAPTER_L_3, PLAY_FLAG_HARD);
        GradoCh03_InitOpeningState();

        /* Confirm real committed CH03.mar terrain & generated class movCostTables. */
        EXPECT(gBmMapTerrain[0][6] == TERRAIN_PLAINS);
        EXPECT(gBmMapTerrain[0][5] == TERRAIN_PLAINS);
        EXPECT(gBmMapTerrain[0][7] == TERRAIN_FORT);
        EXPECT(gBmMapTerrain[0][4] == TERRAIN_PLAINS);
        EXPECT(gBmMapTerrain[1][6] == TERRAIN_THICKET);
        EXPECT(gBmMapTerrain[1][5] == TERRAIN_THICKET);
        EXPECT(archerCls != NULL && archerCls->pMovCostTable[0] != NULL);
        EXPECT(archerCls->pMovCostTable[0][TERRAIN_THICKET] == -1);
        EXPECT(archerCls->pMovCostTable[0][TERRAIN_PLAINS] > 0);
        EXPECT(wyvernCls != NULL && wyvernCls->pMovCostTable[0] != NULL);
        EXPECT(wyvernCls->pMovCostTable[0][TERRAIN_THICKET] > 0);

        /* Occupy (6,0) and (5,0), then run Turn 3 Red Hard reinforcement wave! */
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        EXPECT(amelia != NULL && duessel != NULL);
        amelia->xPos = 6;
        amelia->yPos = 0;
        duessel->xPos = 5;
        duessel->yPos = 0;

        archersBefore = CountRedBySpec(GRADO_CHAR_CH03_CAMP_ARCHER, CLASS_ARCHER, 0);
        RunChapterTurnEvents(3, FACTION_RED);
        EXPECT(CountRedBySpec(GRADO_CHAR_CH03_CAMP_ARCHER, CLASS_ARCHER, 0) == archersBefore + 1);
        EXPECT(HasRedUnitAt(7, 0, GRADO_CHAR_CH03_HOLDOUT_WYVERN, CLASS_WYVERN_RIDER, 5));
        EXPECT(HasRedUnitAt(8, 0, GRADO_CHAR_CH03_HOLDOUT_WYVERN, CLASS_WYVERN_RIDER, 5));

        for (ri = FACTION_RED + 1; ri < FACTION_PURPLE; ri++)
        {
            struct Unit * u = GetUnit(ri);
            if (UNIT_IS_VALID(u)
                && u->pCharacterData->number == GRADO_CHAR_CH03_CAMP_ARCHER
                && u->level == 5)
            {
                spawnedArcher = u;
                break;
            }
        }
        EXPECT(spawnedArcher != NULL);
        EXPECT(!(spawnedArcher->xPos == 6 && spawnedArcher->yPos == 0));
        EXPECT(!(spawnedArcher->xPos == 5 && spawnedArcher->yPos == 0));
        EXPECT(!(spawnedArcher->xPos == 6 && spawnedArcher->yPos == 1));
        EXPECT(!(spawnedArcher->xPos == 5 && spawnedArcher->yPos == 1));
        EXPECT(gBmMapTerrain[spawnedArcher->yPos][spawnedArcher->xPos] != TERRAIN_THICKET);
        EXPECT(archerCls->pMovCostTable[0][gBmMapTerrain[spawnedArcher->yPos][spawnedArcher->xPos]] > 0);
        EXPECT(spawnedArcher->xPos == 4 && spawnedArcher->yPos == 0);

        /* Also verify when (4,0) is occupied too: archer rejects BOTH (6,1) and (5,1) thickets -> lands at (6,2)! */
        ResetTestWorld(CHAPTER_L_3, PLAY_FLAG_HARD);
        GradoCh03_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        EXPECT(amelia != NULL && duessel != NULL && cormag != NULL);
        amelia->xPos = 6; amelia->yPos = 0;
        duessel->xPos = 5; duessel->yPos = 0;
        cormag->xPos = 4; cormag->yPos = 0;

        RunChapterTurnEvents(3, FACTION_RED);
        spawnedArcher = NULL;
        for (ri = FACTION_RED + 1; ri < FACTION_PURPLE; ri++)
        {
            struct Unit * u = GetUnit(ri);
            if (UNIT_IS_VALID(u)
                && u->pCharacterData->number == GRADO_CHAR_CH03_CAMP_ARCHER
                && u->level == 5)
            {
                spawnedArcher = u;
                break;
            }
        }
        EXPECT(spawnedArcher != NULL);
        EXPECT(gBmMapTerrain[spawnedArcher->yPos][spawnedArcher->xPos] != TERRAIN_THICKET);
        EXPECT(archerCls->pMovCostTable[0][gBmMapTerrain[spawnedArcher->yPos][spawnedArcher->xPos]] > 0);
        EXPECT(spawnedArcher->xPos == 6 && spawnedArcher->yPos == 2);

        /* Contrast: flying CLASS_WYVERN_RIDER has movCost[TERRAIN_THICKET] == 1 > 0, so when (6,0)/(5,0)/(7,0)
         * are occupied it legitimately uses (6,1), proving class-specific movement costs are honored! */
        {
            static const struct UnitDefinition kFlyTest[2] = {
                {
                    .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
                    .classIndex = CLASS_WYVERN_RIDER,
                    .allegiance = FACTION_ID_RED,
                    .level = 11,
                    .xPosition = 6,
                    .yPosition = 0,
                },
                { 0 },
            };
            Grado_LoadUnitsSafe(kFlyTest);
            EXPECT(HasRedUnitAt(6, 1, GRADO_CHAR_CH03_HOLDOUT_WYVERN, CLASS_WYVERN_RIDER, 11));
        }

        /* NULL pMovCostTable fallback (CLASS_GORGONEGG has NULL movCostTable) rejects TERRAIN_THICKET too! */
        {
            static const struct UnitDefinition kNullMovTest[2] = {
                {
                    .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER,
                    .classIndex = CLASS_GORGONEGG,
                    .allegiance = FACTION_ID_RED,
                    .level = 12,
                    .xPosition = 5,
                    .yPosition = 1, /* TERRAIN_THICKET on CH03.mar */
                },
                { 0 },
            };
            struct Unit * egg = NULL;
            EXPECT(eggCls != NULL && eggCls->pMovCostTable[0] == NULL);
            Grado_LoadUnitsSafe(kNullMovTest);
            for (ri = FACTION_RED + 1; ri < FACTION_PURPLE; ri++)
            {
                struct Unit * u = GetUnit(ri);
                if (UNIT_IS_VALID(u)
                    && u->pCharacterData->number == GRADO_CHAR_CH04_CHASM_MONSTER
                    && u->level == 12)
                {
                    egg = u;
                    break;
                }
            }
            EXPECT(egg != NULL);
            EXPECT(!(egg->xPos == 5 && egg->yPos == 1));
            EXPECT(gBmMapTerrain[egg->yPos][egg->xPos] != TERRAIN_THICKET);
        }
    }
}

/* -------------------------------------------------------------------------
 * Round-6 review regressions (6362321941):
 *   1. 4938638598 (ch01_events.c): If Garr is killed/absent/undeployed before
 *      Turn 5 while other enemies remain, Turn 5 skips GRADO_MSG_SCN_CH01_BOSS_AGGRO
 *      (GradoCh01_SwitchBossToAggro sets EVT_SLOT_C = 0); when Garr is alive
 *      and deployed, Turn 5 switches AI to aggro and displays his charge dialogue.
 *   2. 4938638670 (ch03_events.c): If Baldric withdraws before Turn 2 (HP
 *      threshold, lethal defeat event, or faction switch setting EVFLAG_TMP(19))
 *      or is dead/absent, Turn 2 skips GRADO_MSG_SCN_CH03_REINFORCE_WARN and
 *      does not set GRADO_FLAG_CH03_WARN; sibling Talk/Banner/PostAction events
 *      likewise never replay GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW after he has
 *      already withdrawn.
 *   3. 4938638714 (ch04_events.c): If Hagen is defeated/absent/undeployed before
 *      Turn 3, Turn 3 skips GRADO_MSG_SCN_CH04_BOSS_AGGRO (EVT_SLOT_C = 0) while
 *      STILL spawning the independent R1 reinforcement wave (Normal and Hard);
 *      when Hagen is alive and deployed, Turn 3 both spawns R1 and shows orders.
 * ------------------------------------------------------------------------- */
static void RunTestRound6ReviewRegressions(void)
{
    /* 1. 4938638598: CH-01 Turn 5 Garr aggro dialogue guarded by alive+deployed check. */
    {
        struct Unit * garr;

        /* Positive control: Garr alive and deployed -> AI aggro + BOSS_AGGRO dialogue. */
        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        garr = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);
        EXPECT(garr != NULL && garr->ai1 == AI_A_03 && garr->ai2 == AI_B_03);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(5, FACTION_RED);
        EXPECT(gEventSlots[EVT_SLOT_C] == 1);
        EXPECT(CheckFlag(EVFLAG_TMP(15)));
        EXPECT(garr->ai1 == AI_A_00 && garr->ai2 == AI_B_00);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH01_BOSS_AGGRO));

        /* Early Garr defeat (cleared from map while other enemies remain) -> no dialogue. */
        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        garr = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);
        EXPECT(garr != NULL);
        ClearUnit(garr);
        EXPECT(CountFactionUnits(FACTION_RED, 0) > 0);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(5, FACTION_RED);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(CheckFlag(EVFLAG_TMP(15)));
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH01_BOSS_AGGRO));

        /* Early Garr defeat (US_DEAD / 0 HP while other enemies remain) -> no AI mutation, no dialogue. */
        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        garr = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);
        EXPECT(garr != NULL);
        garr->curHP = 0;
        garr->state |= US_DEAD;
        EXPECT(CountFactionUnits(FACTION_RED, 0) > 0);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(5, FACTION_RED);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(garr->ai1 == AI_A_03 && garr->ai2 == AI_B_03);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH01_BOSS_AGGRO));

        /* Undeployed Garr -> no AI mutation, no dialogue. */
        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        garr = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);
        EXPECT(garr != NULL);
        garr->state |= US_NOT_DEPLOYED;
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(5, FACTION_RED);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(garr->ai1 == AI_A_03 && garr->ai2 == AI_B_03);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH01_BOSS_AGGRO));
    }

    /* 2. 4938638670: CH-03 Turn 2 Baldric warning + sibling Talk/Banner/PostAction guards. */
    {
        struct Unit * baldric;
        struct Unit * amelia;
        u16 val = 0;

        /* Positive control: Baldric active on Turn 2 -> sets WARN and displays REINFORCE_WARN. */
        ResetTestWorld(CHAPTER_L_3, 0);
        GradoCh03_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) != NULL);
        EXPECT(!CheckFlag(EVFLAG_TMP(19)));
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(2, FACTION_BLUE);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_REINFORCE_WARN));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WARN, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        /* Early withdrawal before Turn 2 via HP <= 10 threshold -> Turn 2 skips warning & flag. */
        ResetTestWorld(CHAPTER_L_3, 0);
        GradoCh03_InitOpeningState();
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL);
        baldric->curHP = 5;
        GradoCh03_CheckBaldricWithdraw();
        EXPECT(CheckFlag(EVFLAG_TMP(19)));
        EXPECT(GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(2, FACTION_BLUE);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_REINFORCE_WARN));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WARN, CHAPTER_L_3, &val) != GRADO_STATE_VALUE_VALID || val == 0);

        /* Sibling: Cormag talks to Kahn AFTER Baldric already withdrew -> switches squad,
         * shows TALK_KAHN (not TALK_KAHN_AMELIA) + FACTION_SWITCH_ALIVE, does NOT replay BALDRIC_WITHDRAW! */
        sDisplayedMsgCount = 0;
        RunChapterCharEvent(GRADO_CHAR_CORMAG, GRADO_CHAR_NPC_CH03_KAHN);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_TALK_KAHN));
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_TALK_KAHN_AMELIA));
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE));
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 3);

        /* Shared EVFLAG_TMP(20): Amelia cannot re-trigger Kahn Talk after Cormag already spoke. */
        sDisplayedMsgCount = 0;
        RunChapterCharEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_NPC_CH03_KAHN);
        EXPECT(sDisplayedMsgCount == 0);

        /* Sibling: Capturing Command Banner (8,2) AFTER Cormag already switched the squad ->
         * displays ONLY OMEN_BANNER, never replays FACTION_SWITCH_ALIVE or BALDRIC_WITHDRAW! */
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        amelia->xPos = 8;
        amelia->yPos = 2;
        gActiveUnit = amelia;
        sDisplayedMsgCount = 0;
        RunChapterWaitEvents();
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_OMEN_BANNER));
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE));
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW));

        /* Finding 2 regression: Amelia talks to Kahn even when Cormag is retired/absent ->
         * displays recruiter-specific TALK_KAHN_AMELIA (never Cormag's TALK_KAHN), switches
         * wavering squad, and sets shared EVFLAG_TMP(20). */
        ResetTestWorld(CHAPTER_L_3, 0);
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, CHAPTER_L_3, 1);
        GradoCh03_InitOpeningState();
        {
            struct Unit * cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
            if (cormag != NULL)
                ClearUnit(cormag);
        }
        EXPECT(GetUnitFromCharId(GRADO_CHAR_CORMAG) == NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_AMELIA) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN) != NULL);
        sDisplayedMsgCount = 0;
        RunChapterCharEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_NPC_CH03_KAHN);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_TALK_KAHN_AMELIA));
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_TALK_KAHN));
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE));
        EXPECT(CheckFlag(EVFLAG_TMP(20)));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 3);
        sDisplayedMsgCount = 0;
        RunChapterCharEvent(GRADO_CHAR_CORMAG, GRADO_CHAR_NPC_CH03_KAHN);
        EXPECT(sDisplayedMsgCount == 0);

        /* Early withdrawal before Turn 2 via lethal defeat event -> Turn 2 skips warning,
         * and subsequent Banner capture switches squad without replaying BALDRIC_WITHDRAW! */
        ResetTestWorld(CHAPTER_L_3, 0);
        GradoCh03_InitOpeningState();
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL);
        baldric->curHP = 0;
        sTestBattleEventActive = 1;
        RunCompiledEventScr(EventScr_GradoCh03_BaldricWithdraw);
        sTestBattleEventActive = 0;
        ClearUnit(baldric);
        EXPECT(CheckFlag(EVFLAG_TMP(19)));
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(2, FACTION_BLUE);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_REINFORCE_WARN));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WARN, CHAPTER_L_3, &val) != GRADO_STATE_VALUE_VALID || val == 0);

        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        amelia->xPos = 8;
        amelia->yPos = 2;
        gActiveUnit = amelia;
        sDisplayedMsgCount = 0;
        RunChapterWaitEvents();
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_OMEN_BANNER));
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE));
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 3);

        /* Early withdrawal before Turn 2 via Turn 1 Banner capture -> Turn 2 skips warning. */
        ResetTestWorld(CHAPTER_L_3, 0);
        GradoCh03_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        amelia->xPos = 8;
        amelia->yPos = 2;
        gActiveUnit = amelia;
        sDisplayedMsgCount = 0;
        RunChapterWaitEvents();
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW));
        EXPECT(CheckFlag(EVFLAG_TMP(19)));
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(2, FACTION_BLUE);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_REINFORCE_WARN));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_WARN, CHAPTER_L_3, &val) != GRADO_STATE_VALUE_VALID || val == 0);

        /* Baldric absent/dead even without EVFLAG_TMP(19) -> Turn 2 skips warning & Turn 8 stays silent. */
        ResetTestWorld(CHAPTER_L_3, 0);
        GradoCh03_InitOpeningState();
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL);
        baldric->curHP = 0;
        baldric->state |= US_DEAD;
        EXPECT(!CheckFlag(EVFLAG_TMP(19)));
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(2, FACTION_BLUE);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_REINFORCE_WARN));
        RunChapterTurnEvents(8, FACTION_BLUE);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW));
        EXPECT(CheckFlag(EVFLAG_TMP(19)));
    }

    /* 3. 4938638714: CH-04 Turn 3 Hagen orders guarded by alive+deployed check while
     *    independent R1 reinforcements ALWAYS spawn on Normal and Hard. */
    {
        struct Unit * hagen;
        int redBefore;

        /* Positive control (Normal): Hagen alive -> spawns 2 R1 Revenants, AI aggro, shows BOSS_AGGRO. */
        ResetTestWorld(CHAPTER_L_4, 0);
        GradoCh04_InitOpeningState();
        hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
        EXPECT(hagen != NULL && hagen->ai1 == AI_A_03 && hagen->ai2 == AI_B_03);
        redBefore = CountFactionUnits(FACTION_RED, 0);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(3, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redBefore + 2);
        EXPECT(HasRedUnitAt(17, 6, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 5));
        EXPECT(HasRedUnitAt(17, 7, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 5));
        EXPECT(CheckFlag(EVFLAG_TMP(22)));
        EXPECT(CheckFlag(EVFLAG_TMP(15)));
        EXPECT(gEventSlots[EVT_SLOT_C] == 1);
        EXPECT(hagen->ai1 == AI_A_00 && hagen->ai2 == AI_B_00);
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_BOSS_AGGRO));

        /* Early Hagen defeat (ClearUnit / absent, Normal) -> STILL spawns 2 R1 Revenants, NO dialogue! */
        ResetTestWorld(CHAPTER_L_4, 0);
        GradoCh04_InitOpeningState();
        hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
        EXPECT(hagen != NULL);
        ClearUnit(hagen);
        redBefore = CountFactionUnits(FACTION_RED, 0);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(3, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redBefore + 2);
        EXPECT(HasRedUnitAt(17, 6, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 5));
        EXPECT(HasRedUnitAt(17, 7, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 5));
        EXPECT(CheckFlag(EVFLAG_TMP(22)));
        EXPECT(CheckFlag(EVFLAG_TMP(15)));
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_BOSS_AGGRO));

        /* Early Hagen defeat (US_DEAD / 0 HP, Hard) -> STILL spawns 3 Hard R1 monsters, NO AI mutation, NO dialogue! */
        ResetTestWorld(CHAPTER_L_4, PLAY_FLAG_HARD);
        GradoCh04_InitOpeningState();
        hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
        EXPECT(hagen != NULL);
        hagen->curHP = 0;
        hagen->state |= US_DEAD;
        redBefore = CountFactionUnits(FACTION_RED, 0);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(3, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redBefore + 3);
        EXPECT(HasRedUnitAt(17, 6, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 6));
        EXPECT(HasRedUnitAt(17, 7, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_REVENANT, 6));
        EXPECT(HasRedUnitAt(17, 5, GRADO_CHAR_CH04_CHASM_MONSTER, CLASS_GARGOYLE, 6));
        EXPECT(hagen->ai1 == AI_A_03 && hagen->ai2 == AI_B_03);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_BOSS_AGGRO));

        /* Undeployed Hagen (Normal) -> STILL spawns 2 R1 Revenants, NO AI mutation, NO dialogue! */
        ResetTestWorld(CHAPTER_L_4, 0);
        GradoCh04_InitOpeningState();
        hagen = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
        EXPECT(hagen != NULL);
        hagen->state |= US_NOT_DEPLOYED;
        redBefore = CountFactionUnits(FACTION_RED, 0);
        sDisplayedMsgCount = 0;
        RunChapterTurnEvents(3, FACTION_RED);
        EXPECT(CountFactionUnits(FACTION_RED, 0) == redBefore + 2);
        EXPECT(hagen->ai1 == AI_A_03 && hagen->ai2 == AI_B_03);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(sDisplayedMsgCount == 0);
        EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_BOSS_AGGRO));
    }
}

/* -------------------------------------------------------------------------
 * PR #542 Review 6402353068 / 6402474630 (4970916441 / 4971022759):
 * Audit actual spawned unit AI values (numeric ai2 == 12 == AI_B_0C) against
 * gRedAiEscapePoints / gGreenAiEscapePoints across initial formations and
 * all reinforcement waves for CH-01, CH-03, and CH-04 (Easy/Normal/Hard),
 * plus a red escape-only negative control independent of macro spelling.
 * ------------------------------------------------------------------------- */
static int HasNonEmptyEscapePoints(const struct AiEscapePt * pts)
{
    return (pts != NULL && pts[0].x != 0xFF) ? 1 : 0;
}

static int CheckSpawnedEscapeAiValid(u8 chapterIndex)
{
    int i;

    for (i = FACTION_RED + 1; i < FACTION_RED + 0x40; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & US_DEAD) != 0)
            continue;
        if (u->ai2 == 12 && !HasNonEmptyEscapePoints(gRedAiEscapePoints[chapterIndex]))
            return 0;
    }
    for (i = FACTION_GREEN + 1; i < FACTION_GREEN + 0x40; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & US_DEAD) != 0)
            continue;
        if (u->ai2 == 12 && !HasNonEmptyEscapePoints(gGreenAiEscapePoints[chapterIndex]))
            return 0;
    }
    return 1;
}

static void RunTestRound7EscapeAiAudit(void)
{
    static const u8 kDiffFlags[3] = { PLAY_FLAG_TUTORIAL, 0, PLAY_FLAG_HARD };
    static const u8 kCh04Civs[4] = {
        GRADO_CHAR_CH04_CIV_01,
        GRADO_CHAR_CH04_CIV_02,
        GRADO_CHAR_CH04_CIV_03,
        GRADO_CHAR_CH04_CIV_04,
    };
    int d;

    for (d = 0; d < 3; d++)
    {
        int c;
        struct Unit * red;

        /* CH-01 initial + R1 + R2 */
        ResetTestWorld(CHAPTER_L_1, kDiffFlags[d]);
        GradoCh01_InitOpeningState();
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_1) == 1);
        GradoCh01_SpawnReinforceWave1();
        GradoCh01_SpawnReinforceWave2();
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_1) == 1);
        red = GetUnitFromCharId(GRADO_CHAR_CH01_DESERTER);
        EXPECT(red != NULL);
        red->ai2 = 12;
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_1) == 0);

        /* CH-03 initial + R1 turns 3..4 */
        ResetTestWorld(CHAPTER_L_3, kDiffFlags[d]);
        GradoCh03_InitOpeningState();
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_3) == 1);
        GradoCh03_SpawnReinforceWave(3);
        GradoCh03_SpawnReinforceWave(4);
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_3) == 1);
        red = GetUnitFromCharId(GRADO_CHAR_CH03_HOLDOUT_WYVERN);
        EXPECT(red != NULL);
        red->ai2 = 12;
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_3) == 0);

        /* CH-04 initial + R1 turns 3..5 + R2, preserving all 4 green escape civilians */
        ResetTestWorld(CHAPTER_L_4, kDiffFlags[d]);
        GradoCh04_InitOpeningState();
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_4) == 1);
        for (c = 0; c < 4; c++)
        {
            struct Unit * civ = GetUnitFromCharId(kCh04Civs[c]);
            EXPECT(civ != NULL && UNIT_FACTION(civ) == FACTION_GREEN && civ->ai2 == 12);
        }
        GradoCh04_SpawnReinforceWave1(3);
        GradoCh04_SpawnReinforceWave1(5);
        GradoCh04_SpawnReinforceWave2();
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_4) == 1);
        red = GetUnitFromCharId(GRADO_CHAR_CH04_CHASM_MONSTER);
        EXPECT(red != NULL);
        red->ai2 = 12;
        EXPECT(CheckSpawnedEscapeAiValid(CHAPTER_L_4) == 0);
    }
}

/* Issue #567 behavioral EventScr tests:
 *  (1) CH-01 (8,5) House Visit dispatched through real StartAvailableTileEvent(8, 5):
 *      first visit grants exactly 1 ITEM_LANCE_JAVELIN; second visit does NOT grant another;
 *      full 5-slot inventory delivers the Javelin to convoy without dropping it.
 *  (2) CH-04 EventScr_GradoCh04_Ending for evacuation counts 0, 1, 2, 3, and 4:
 *      0 -> no reward, 1-2 -> 1 Vulnerary, 3-4 -> 1 Elixir, tested for BOTH open inventory
 *      and full 5-slot inventory (convoy overflow delivery). */
static void RunTestCh01HouseJavelinAndCh04EvacRewards(void)
{
    static const u8 kCh04Civs[4] = {
        GRADO_CHAR_CH04_CIV_01,
        GRADO_CHAR_CH04_CIV_02,
        GRADO_CHAR_CH04_CIV_03,
        GRADO_CHAR_CH04_CIV_04,
    };
    int evacCount, fullInv;

    /* 1a. CH-01 House (8,5): first Visit grants exactly 1 ITEM_LANCE_JAVELIN; replay grants 0. */
    {
        struct Unit * amelia;
        int k;

        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = 0;
        amelia->xPos = 8;
        amelia->yPos = 5;
        gActiveUnit = amelia;

        EXPECT(gBmMapTerrain[5][8] == TERRAIN_HOUSE);
        EXPECT(GetAvailableTileEventCommand(8, 5) == TILE_COMMAND_VISIT);
        EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);
        EXPECT(CountUnitItemId(amelia, ITEM_LANCE_JAVELIN) == 0);
        EXPECT(CountConvoyItemId(ITEM_LANCE_JAVELIN) == 0);

        sAutoRunCalledEvents = 1;
        StartAvailableTileEvent(8, 5);
        sAutoRunCalledEvents = 0;

        EXPECT(CheckFlag(EVFLAG_TMP(22)));
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH01_VISIT_HOUSE));
        EXPECT(sLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH01_VISIT_HOUSE);
        EXPECT(sPopupItemGotCount == 1 && sLastPopupItem == ITEM_LANCE_JAVELIN);
        EXPECT(CountUnitItemId(amelia, ITEM_LANCE_JAVELIN) == 1);
        EXPECT(CountConvoyItemId(ITEM_LANCE_JAVELIN) == 0);
        EXPECT(GetAvailableTileEventCommand(8, 5) == TILE_COMMAND_NONE);

        /* Second visit at (8,5) must NOT grant a second Javelin. */
        sAutoRunCalledEvents = 1;
        StartAvailableTileEvent(8, 5);
        sAutoRunCalledEvents = 0;
        EXPECT(sPopupItemGotCount == 1);
        EXPECT(CountUnitItemId(amelia, ITEM_LANCE_JAVELIN) == 1);
        EXPECT(CountConvoyItemId(ITEM_LANCE_JAVELIN) == 0);
    }

    /* 1b. CH-01 House (8,5): full 5-slot inventory delivers Javelin to convoy once. */
    {
        struct Unit * amelia;
        int k;

        ResetTestWorld(CHAPTER_L_1, 0);
        GradoCh01_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = ITEM_LANCE_IRON;
        amelia->xPos = 8;
        amelia->yPos = 5;
        gActiveUnit = amelia;

        sAutoRunCalledEvents = 1;
        StartAvailableTileEvent(8, 5);
        StartAvailableTileEvent(8, 5);
        sAutoRunCalledEvents = 0;

        EXPECT(CheckFlag(EVFLAG_TMP(22)));
        EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH01_VISIT_HOUSE));
        EXPECT(sLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH01_VISIT_HOUSE);
        EXPECT(sPopupItemGotCount == 1 && sLastPopupItem == ITEM_LANCE_JAVELIN);
        EXPECT(sOverflowConvoyCount == 1 && sLastOverflowItem == ITEM_LANCE_JAVELIN);
        EXPECT(CountUnitItemId(amelia, ITEM_LANCE_IRON) == UNIT_ITEM_COUNT);
        EXPECT(CountUnitItemId(amelia, ITEM_LANCE_JAVELIN) == 0);
        EXPECT(CountConvoyItemId(ITEM_LANCE_JAVELIN) == 1);
    }

    /* 2. CH-04 EventScr_GradoCh04_Ending: evacuation counts 0..4 with open & full 5-slot inventory. */
    for (fullInv = 0; fullInv <= 1; fullInv++)
    {
        for (evacCount = 0; evacCount <= 4; evacCount++)
        {
            struct Unit * amelia;
            u16 val = 0;
            int k;

            ResetTestWorld(CHAPTER_L_4, 0);
            GradoCh04_InitOpeningState();
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            EXPECT(amelia != NULL);
            for (k = 0; k < UNIT_ITEM_COUNT; k++)
                amelia->items[k] = fullInv ? ITEM_LANCE_IRON : 0;

            for (k = 0; k < evacCount; k++)
                EXPECT(GradoCh04_EvacuateCivilianByPid(kCh04Civs[k]) == 1);
            if (evacCount > 0)
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &val)
                       == GRADO_STATE_VALUE_VALID && val == (u16)evacCount);

            RunCompiledEventScr((const EventScr *)gGradoCh04Events.endingSceneEvents);

            if (evacCount == 0)
            {
                EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_ZERO));
                EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_REWARD_HIGH));
                EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_REWARD_MID));
                EXPECT(sLastMsgBeforeGiveItem == 0);
                EXPECT(sPopupItemGotCount == 0);
                EXPECT(sOverflowConvoyCount == 0);
                EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 0);
                EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 0);
                EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
                EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
            }
            else if (evacCount == 1 || evacCount == 2)
            {
                EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_MID));
                EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_REWARD_MID));
                EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_REWARD_HIGH));
                EXPECT(sLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH04_END_01_REWARD_MID);
                EXPECT(sPopupItemGotCount == 1 && sLastPopupItem == ITEM_VULNERARY);
                if (!fullInv)
                {
                    EXPECT(sOverflowConvoyCount == 0);
                    EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 1);
                    EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 0);
                    EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
                    EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
                }
                else
                {
                    EXPECT(sOverflowConvoyCount == 1 && sLastOverflowItem == ITEM_VULNERARY);
                    EXPECT(CountUnitItemId(amelia, ITEM_LANCE_IRON) == UNIT_ITEM_COUNT);
                    EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 0);
                    EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 1);
                    EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
                }
            }
            else
            {
                EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_HIGH));
                EXPECT(TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_REWARD_HIGH));
                EXPECT(!TestMsgWasDisplayed(GRADO_MSG_SCN_CH04_END_01_REWARD_MID));
                EXPECT(sLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH04_END_01_REWARD_HIGH);
                EXPECT(sPopupItemGotCount == 1 && sLastPopupItem == ITEM_ELIXIR);
                if (!fullInv)
                {
                    EXPECT(sOverflowConvoyCount == 0);
                    EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 1);
                    EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 0);
                    EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
                    EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
                }
                else
                {
                    EXPECT(sOverflowConvoyCount == 1 && sLastOverflowItem == ITEM_ELIXIR);
                    EXPECT(CountUnitItemId(amelia, ITEM_LANCE_IRON) == UNIT_ITEM_COUNT);
                    EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 0);
                    EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 1);
                    EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
                }
            }
        }
    }
}

int main(void)
{
    RunTestCh01Main();
    RunTestCh03Main();
    RunTestCh04Main();
    RunTestRetreatAllFourAxes();
    RunTestSoftlockAndCarryover();
    RunTestCh04AmeliaEscapedThenLastAllyDefeated();
    RunTestVillageMapChangesAndPillage();
    RunTestCh04ReinforcementsAllDifficulties();
    RunTestRound3ReviewRegressions();
    RunTestRound4ReviewRegressions();
    RunTestRound6ReviewRegressions();
    RunTestRound7EscapeAiAudit();
    RunTestCh01HouseJavelinAndCh04EvacRewards();

    printf(
        "{\"status\":\"ok\","
        "\"tests\":[\"TEST-CH01-MAIN\",\"TEST-CH03-MAIN\",\"TEST-CH04-MAIN\","
        "\"TEST-RETREAT-ALL\",\"TEST-SOFTLOCK\"],"
        "\"regressions\":[\"CH04-EVAC-DEFEAT-ORDER\",\"VILLAGE-MAPCHANGES-PILLAGE\","
        "\"CH04-REINFORCE-ALL-DIFFICULTIES\",\"ROUND3-ROSTER-VISIT-ESCAPE\","
        "\"ROUND4-AUTONOMOUS-EVAC-WYVERN-COUNTS-SPAWN-MOVCOST\","
        "\"ROUND6-TURN-EVENT-DEAD-WITHDRAWN-BOSS-GUARDS\","
        "\"ROUND7-SPAWNED-ESCAPE-AI-AUDIT\","
        "\"CH01-HOUSE-JAVELIN-CH04-EVAC-REWARDS\"],"
        "\"ch01_house_javelin_verified\":true,"
        "\"ch04_evac_reward_tiers_verified\":true}\n"
    );
    return 0;
}
