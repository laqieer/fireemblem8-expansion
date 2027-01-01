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
#include "../include/grado_visuals.h"
#include "grado_test_ranks.h"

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
static u8 sTestBmMapUnitRows[32][32];
static u8 * sTestBmMapUnitPtrs[32];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
static u16 sTestBmMapBaseTiles[32][32];
struct Vec2 gBmMapSize = { 26, 18 };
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

/* Production EventScr bytecode interpreter + interactive MenuDef driver telemetry. */
struct TestMenuAction {
    int isBPress;
    int itemIndex;
};
static struct TestMenuAction sMenuQueue[64];
static int sMenuQueueHead = 0;
static int sMenuQueueTail = 0;
static int sMenuCallCount = 0;
static int sMenuBBlockedCount = 0;
static int sMenuBCancelCount = 0;
static u16 sMenuSelectedLabels[64];
static int sMenuSelectedCount = 0;

static u32 sEvtBits = 0u;
static u16 sEvBitModify = 0u;
static u16 sEvBitModifyLog[32];
static int sEvBitModifyLogCount = 0;
static u8 sActiveTextType = 0u;
static u16 sShownTextLog[64];
static int sShownTextCount = 0;
static u16 sShownBgLog[16];
static int sShownBgCount = 0;
static u8 sFadeLog[32];
static int sFadeLogCount = 0;
static int sCleanCount = 0;
static int sStallTotal = 0;
static int sQuakeStartCount = 0;
static int sQuakeEndCount = 0;
static int sQuakeActive = 0;
static u8 sQuakeDirection = 0;
static u8 sQuakePlaySe = 0;
static u16 sTileChangeLog[16];
static int sTileChangeCount = 0;
static u16 sGivenItems[16];
static int sGivenItemCount = 0;
static int sMnc2Count = 0;
static u16 sLastMnc2Chapter = 0xFFFFu;
static int sGameOverCalls = 0;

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
extern u8 UnitActionMenu_CanSeize(const struct MenuItemDef * def, int number);
extern u8 VendorCommandUsability(const struct MenuItemDef * def, int number);

static void ResetEventTrace(void)
{
    sMenuQueueHead = 0;
    sMenuQueueTail = 0;
    sMenuCallCount = 0;
    sMenuBBlockedCount = 0;
    sMenuBCancelCount = 0;
    sMenuSelectedCount = 0;
    sEvtBits = 0u;
    sEvBitModify = 0u;
    sEvBitModifyLogCount = 0;
    sActiveTextType = 0u;
    sShownTextCount = 0;
    sShownBgCount = 0;
    sFadeLogCount = 0;
    sCleanCount = 0;
    sStallTotal = 0;
    sQuakeStartCount = 0;
    sQuakeEndCount = 0;
    sQuakeActive = 0;
    sQuakeDirection = 0;
    sQuakePlaySe = 0;
    sTileChangeCount = 0;
    sGivenItemCount = 0;
    sMnc2Count = 0;
    sLastMnc2Chapter = 0xFFFFu;
    sGameOverCalls = 0;
}

static void PushMenuSelect(int itemIndex)
{
    EXPECT(sMenuQueueTail < 64);
    sMenuQueue[sMenuQueueTail].isBPress = 0;
    sMenuQueue[sMenuQueueTail].itemIndex = itemIndex;
    sMenuQueueTail++;
}

static void PushMenuBPress(void)
{
    EXPECT(sMenuQueueTail < 64);
    sMenuQueue[sMenuQueueTail].isBPress = 1;
    sMenuQueue[sMenuQueueTail].itemIndex = -1;
    sMenuQueueTail++;
}

static int TraceHasText(u16 msgId)
{
    int i;
    for (i = 0; i < sShownTextCount; i++)
        if (sShownTextLog[i] == msgId)
            return TRUE;
    return FALSE;
}

static int TraceHasBg(u16 bgId)
{
    int i;
    for (i = 0; i < sShownBgCount; i++)
        if (sShownBgLog[i] == bgId)
            return TRUE;
    return FALSE;
}

static int TraceHasTileChange(u16 id)
{
    int i;
    for (i = 0; i < sTileChangeCount; i++)
        if (sTileChangeLog[i] == id)
            return TRUE;
    return FALSE;
}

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
    ResetEventTrace();

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], 1, sizeof(sTestBmMapTerrainRows[y]));
        memset(sTestBmMapBaseTiles[y], 0, sizeof(sTestBmMapBaseTiles[y]));
    }
    for (i = 0; i < 0x100; i++)
    {
        memset(&sTestCharData[i], 0, sizeof(sTestCharData[i]));
        memset(&sTestClassData[i], 0, sizeof(sTestClassData[i]));
        sTestCharData[i].number = (u8)i;
        sTestClassData[i].number = (u8)i;
    }
    GradoTest_InitRealRanksAndAttributes(sTestCharData, sTestClassData);
    sTestCharData[GRADO_CHAR_AMELIA].attributes |= CA_FEMALE | CA_LORD;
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

/* Mirrors real src/bmunit.c::LoadUnit + UnitLoadStatsFromChracter + UnitAutolevelWExp:
 * copies class baseRanks overridden by non-zero character baseRanks, instantiates items via
 * real MakeNewItem, and autolevels weapon ranks ONLY when uDef->autolevel is TRUE. */
struct Unit * LoadUnit(const struct UnitDefinition * d)
{
    int faction, k;
    struct Unit * u;
    if (d == NULL || d->charIndex == 0)
        return NULL;
    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
    u = (faction == FACTION_BLUE) ? GetUnitFromCharId(d->charIndex) : NULL;
    if (u == NULL) u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);
    u->pCharacterData = &sTestCharData[d->charIndex];
    u->pClassData = &sTestClassData[d->classIndex];
    u->level = d->level;
    u->maxHP = 28;
    u->curHP = 28;
    u->pow = 10;
    u->skl = 10;
    u->spd = 10;
    u->def = 8;
    u->res = 6;
    u->lck = 5;
    u->xPos = d->xPosition;
    u->yPos = d->yPosition;
    u->ai1 = d->ai[0];
    u->ai2 = d->ai[1];
    u->ai_config = (u16)(d->ai[2] | (d->ai[3] << 8));
    for (k = 0; k < 8; k++)
    {
        u->ranks[k] = u->pClassData->baseRanks[k];
        if (u->pCharacterData->baseRanks[k] != 0)
            u->ranks[k] = u->pCharacterData->baseRanks[k];
    }
    for (k = 0; k < UNIT_ITEM_COUNT; k++)
        u->items[k] = 0;
    for (k = 0; k < 4 && d->items[k] != 0; k++)
        u->items[k] = (u16)MakeNewItem(d->items[k]);
    if (d->autolevel)
    {
        for (k = 0; k < UNIT_ITEM_COUNT && u->items[k] != 0; k++)
        {
            int item = u->items[k];
            int wType;
            if (!(GetItemAttributes(item) & IA_REQUIRES_WEXP))
                continue;
            if ((GetItemAttributes(item) & IA_WEAPON) && CanUnitUseWeapon(u, item))
                continue;
            if ((GetItemAttributes(item) & IA_STAFF) && CanUnitUseStaff(u, item))
                continue;
            if (GetItemAttributes(item) & IA_LOCK_ANY)
                continue;
            wType = GetItemType(item);
            if (u->ranks[wType] != 0)
                u->ranks[wType] = (u8)GetItemRequiredExp(item);
        }
    }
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

/* Supplementary host MenuDef driver for full-matrix (3x3 + absence) contract sweeps.
 * Authoritative skip/held-input & real src/event.c + src/uimenu.c Menu_Main runtime evidence
 * is proven on the built ARM7TDMI primary ROM by verify_m5_slice.py check-m5-emulator. */
struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p)
{
    (void)p;
    EXPECT(d != NULL && d->menuItems != NULL);
    EXPECT(sEvBitModify == 0x1u);
    sMenuCallCount++;

    while (1)
    {
        struct TestMenuAction act;
        EXPECT(sMenuQueueHead < sMenuQueueTail);
        act = sMenuQueue[sMenuQueueHead++];
        if (act.isBPress)
        {
            u8 res;
            EXPECT(d->onBPress != NULL);
            res = d->onBPress(NULL, NULL);
            if ((res & MENU_ACT_END) != 0)
            {
                sMenuBCancelCount++;
                return NULL;
            }
            /* B was blocked (main choice menu cannot be dismissed without selecting); continue waiting! */
            sMenuBBlockedCount++;
        }
        else
        {
            const struct MenuItemDef * item = &d->menuItems[act.itemIndex];
            EXPECT(item->isAvailable != NULL);
            EXPECT(item->isAvailable(item, act.itemIndex) == MENU_ENABLED);
            EXPECT(item->onSelected != NULL);
            if (sMenuSelectedCount < 64)
                sMenuSelectedLabels[sMenuSelectedCount++] = item->nameMsgId;
            item->onSelected(NULL, NULL);
            return NULL;
        }
    }
}

/* Decode real compiled EventListScr location entries safely on 64-bit hosts (matching M1/M2). */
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

static int FindEventLabelPc(const EventScr * scr, u16 labelId)
{
    int pc = 0;
    int guard = 0;

    while (guard++ < 1024)
    {
        u32 word = (u32)scr[pc];
        u8 cmd = (u8)((word >> 8) & 0xFFu);
        u8 len = (u8)((word >> 4) & 0x0Fu);
        u16 arg0 = (u16)((word >> 16) & 0xFFFFu);
        int step = (len >= 2) ? (len / 2) : 1;

        if (cmd == EV_CMD_LABEL && arg0 == labelId)
            return pc;
        if (cmd == EV_CMD_END)
            break;
        pc += step;
    }
    return -1;
}

/* Real production EventScr bytecode interpreter: executes actual compiled EventScr arrays
 * (ASMC, CALL, SVAL, LABEL, GOTO, BEQ/BNE, EVBIT_MODIFY, TEXTSHOW, BACG, CLEAN, FADE,
 * EARTHQUAKE_START/END, TILECHANGE, GIVEITEMTO, ENUT/ENUF, CHECK_EVENTID, MNC2, ENDA). */
static void RunEventScript(const EventScr * scr)
{
    int pc = 0;
    int steps = 0;

    EXPECT(scr != NULL);
    if (scr == EventScr_GameOver)
    {
        sGameOverCalls++;
        return;
    }
    if (scr == (const EventScr *)EventScr_CommonPrep)
    {
        gPlaySt.chapterStateBits &= ~PLAY_FLAG_PREPSCREEN;
        return;
    }

    while (1)
    {
        u32 word = (u32)scr[pc];
        u8 cmd = (u8)((word >> 8) & 0xFFu);
        u8 len = (u8)((word >> 4) & 0x0Fu);
        u8 sub = (u8)(word & 0x0Fu);
        u16 arg0 = (u16)((word >> 16) & 0xFFFFu);
        int step = (len >= 2) ? (len / 2) : 1;

        EXPECT(++steps <= 512);

        switch (cmd)
        {
            case EV_CMD_NOP:
            case EV_CMD_LABEL:
            case EV_CMD_BGMCHANGE_12:
            case EV_CMD_BGMCHANGE_13:
            case EV_CMD_BGMOVERWRITE:
            case EV_CMD_BGMVOLUMECHANGE:
            case EV_CMD_PLAYSE:
            case EV_CMD_CAMERACONTROL:
            case EV_CMD_ENDTEXT:
                break;

            case EV_CMD_END:
                return;

            case EV_CMD_EVSET:
                if (sub == EVSUBCMD_EVBIT_T)      sEvtBits |= (1u << (arg0 & 31u));
                else if (sub == EVSUBCMD_EVBIT_F) sEvtBits &= ~(1u << (arg0 & 31u));
                else if (sub == EVSUBCMD_ENUT)    SetFlag(arg0);
                else if (sub == EVSUBCMD_ENUF)    ClearFlag(arg0);
                else EXPECT(0);
                break;

            case EV_CMD_EVCHECK:
                if (sub == EVSUBCMD_CHECK_EVBIT)
                    gEventSlots[EVT_SLOT_C] = (sEvtBits >> (arg0 & 31u)) & 1u;
                else if (sub == EVSUBCMD_CHECK_EVENTID)
                    gEventSlots[EVT_SLOT_C] = CheckFlag(arg0) ? 1u : 0u;
                else
                    EXPECT(0);
                break;

            case EV_CMD_SVAL:
                EXPECT(arg0 < EVENT_SLOT_COUNT);
                gEventSlots[arg0] = (u32)scr[pc + 1];
                break;

            case EV_CMD_GOTO:
            {
                int target = FindEventLabelPc(scr, arg0);
                EXPECT(target >= 0);
                pc = target;
                continue;
            }

            case EV_CMD_CALL:
                RunEventScript((const EventScr *)scr[pc + 1]);
                break;

            case EV_CMD_BRANCH:
            {
                u32 slots = (u32)scr[pc + 1];
                u16 s1 = (u16)(slots & 0xFFFFu);
                u16 s2 = (u16)((slots >> 16) & 0xFFFFu);
                int taken = 0;
                EXPECT(s1 < EVENT_SLOT_COUNT && s2 < EVENT_SLOT_COUNT);
                if (sub == EVSUBCMD_BEQ)      taken = (gEventSlots[s1] == gEventSlots[s2]);
                else if (sub == EVSUBCMD_BNE) taken = (gEventSlots[s1] != gEventSlots[s2]);
                else if (sub == EVSUBCMD_BGE) taken = (gEventSlots[s1] >= gEventSlots[s2]);
                else if (sub == EVSUBCMD_BGT) taken = (gEventSlots[s1] >  gEventSlots[s2]);
                else if (sub == EVSUBCMD_BLE) taken = (gEventSlots[s1] <= gEventSlots[s2]);
                else if (sub == EVSUBCMD_BLT) taken = (gEventSlots[s1] <  gEventSlots[s2]);
                else EXPECT(0);
                if (taken)
                {
                    int target = FindEventLabelPc(scr, arg0);
                    EXPECT(target >= 0);
                    pc = target;
                    continue;
                }
                break;
            }

            case EV_CMD_ASMC:
            {
                void (*fn)(ProcPtr) = (void (*)(ProcPtr))scr[pc + 1];
                EXPECT(fn != NULL);
                fn(NULL);
                break;
            }

            case EV_CMD_STALL:
                sStallTotal += arg0;
                break;

            case EV_CMD_EVBITMODIFY:
                sEvBitModify = arg0;
                if (sEvBitModifyLogCount < 32)
                    sEvBitModifyLog[sEvBitModifyLogCount++] = arg0;
                break;

            case EV_CMD_FADE:
                if (sFadeLogCount < 32)
                    sFadeLog[sFadeLogCount++] = sub;
                break;

            case EV_CMD_SETTEXTTYPE:
                sActiveTextType = sub;
                break;

            case EV_CMD_DISPLAYTEXT:
                if (sub == EVSUBCMD_TEXTSHOW || sub == EVSUBCMD_TEXTSHOW2)
                {
                    if (sShownTextCount < 64)
                        sShownTextLog[sShownTextCount++] = arg0;
                }
                break;

            case EV_CMD_SHOWBG:
                /* Match real EventShowTextBgDirect: BACG requires REMOVEPORTRAITS (1) or CG mode (2). */
                EXPECT(sActiveTextType == EVSUBCMD_REMOVEPORTRAITS || sActiveTextType == EVSUBCMD_0x1A22);
                if (sShownBgCount < 16)
                    sShownBgLog[sShownBgCount++] = arg0;
                break;

            case EV_CMD_CLEARSCREEN:
                sCleanCount++;
                sActiveTextType = 0u;
                break;

            case EV_CMD_TILE_CHANGE:
                if (sub == EVSUBCMD_TILECHANGE)
                {
                    const struct MapChange * mc = (const struct MapChange *)GetChapterMapChangesPointer(gPlaySt.chapterIndex);
                    const struct MapChange * found = NULL;
                    EXPECT(mc != NULL);
                    while (mc->id >= 0)
                    {
                        if ((u16)mc->id == arg0)
                        {
                            found = mc;
                            break;
                        }
                        mc++;
                    }
                    EXPECT(found != NULL);
                    EXPECT(found->xOrigin + found->xSize <= gBmMapSize.x);
                    EXPECT(found->yOrigin + found->ySize <= gBmMapSize.y);
                    {
                        const u16 * tiles = (const u16 *)found->data;
                        int ix, iy;
                        EXPECT(tiles != NULL);
                        for (iy = 0; iy < found->ySize; iy++)
                            for (ix = 0; ix < found->xSize; ix++)
                                sTestBmMapBaseTiles[found->yOrigin + iy][found->xOrigin + ix] = *tiles++;
                    }
                    if (sTileChangeCount < 16)
                        sTileChangeLog[sTileChangeCount++] = arg0;
                }
                break;

            case EV_CMD_CHANGECHAPTER:
                sMnc2Count++;
                sLastMnc2Chapter = arg0;
                break;

            case EV_CMD_GIVEITEM:
                if (sub == EVSUBCMD_GIVEITEMTO)
                {
                    struct Unit * dst = (arg0 == (u16)CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(arg0);
                    u16 item = (u16)MakeNewItem((int)gEventSlots[EVT_SLOT_3]);
                    EXPECT(dst != NULL);
                    EXPECT(UnitAddItem(dst, item) == TRUE);
                    if (sGivenItemCount < 16)
                        sGivenItems[sGivenItemCount++] = item;
                }
                else if (sub == EVSUBCMD_GIVEITEMTOMAIN)
                {
                    struct Unit * dst = (arg0 == (u16)CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(arg0);
                    EXPECT(dst != NULL && UNIT_FACTION(dst) == FACTION_BLUE);
                    gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
                }
                break;

            case EV_CMD_EARTHQUAKE:
                if (sub == EVSUBCMD_EARTHQUAKE_START)
                {
                    /* Match real Event42_EarthQuake: activeTextType 0/1/3/4 valid, 2/5 error. */
                    EXPECT(sActiveTextType != 2u && sActiveTextType != 5u);
                    sQuakeStartCount++;
                    sQuakeActive = 1;
                    sQuakeDirection = (u8)(arg0 & 0xFFu);
                    sQuakePlaySe = (u8)((arg0 >> 8) & 0xFFu);
                }
                else if (sub == EVSUBCMD_EARTHQUAKE_END)
                {
                    EXPECT(sQuakeActive == 1);
                    sQuakeActive = 0;
                    sQuakeEndCount++;
                }
                else
                {
                    EXPECT(0);
                }
                break;

            default:
                EXPECT(0);
                break;
        }

        pc += step;
    }
}

/* Dispatch real compiled EventListScr turnBasedEvents for (turn, faction). */
static int DispatchTurnEvents(u8 chapterIndex, int turn, u8 faction)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * scr;
    int fired = 0;

    EXPECT(grp != NULL && grp->turnBasedEvents != NULL);
    scr = grp->turnBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_TURN && (flag == 0 || !CheckFlag(flag)))
        {
            u8 tMin = (u8)(scr[2] & 0xFFu);
            u8 tMax = (u8)((scr[2] >> 8) & 0xFFu);
            u8 fac  = (u8)((scr[2] >> 16) & 0xFFu);
            int maxVal = (tMax == 0) ? (int)tMin : (tMax == 0xFF ? 9999 : (int)tMax);
            if (turn >= (int)tMin && turn <= maxVal && fac == faction)
            {
                const EventScr * ev = (const EventScr *)scr[1];
                if (flag != 0)
                    SetFlag(flag);
                if (ev != NULL && (uintptr_t)ev != EVENT_NOSCRIPT)
                    RunEventScript(ev);
                fired++;
            }
        }
        scr += 3;
    }
    return fired;
}

/* Dispatch real compiled EventListScr miscBasedEvents (AREA / AFEV) matching FE8 RunWaitEvents(). */
static int DispatchMiscWaitEvents(u8 chapterIndex)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * scr;
    int fired = 0;

    EXPECT(grp != NULL && grp->miscBasedEvents != NULL);
    scr = grp->miscBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        int match = 0;

        if (flag == 0 || !CheckFlag(flag))
        {
            if (cmd == EVT_LIST_CMD_AREA && gActiveUnit != NULL)
            {
                s8 x1 = (s8)(scr[2] & 0xFFu);
                s8 y1 = (s8)((scr[2] >> 8) & 0xFFu);
                s8 x2 = (s8)((scr[2] >> 16) & 0xFFu);
                s8 y2 = (s8)((scr[2] >> 24) & 0xFFu);
                if (gActiveUnit->xPos >= x1 && gActiveUnit->xPos <= x2
                    && gActiveUnit->yPos >= y1 && gActiveUnit->yPos <= y2)
                    match = 1;
            }
            else if (cmd == EVT_LIST_CMD_FLAG)
            {
                u32 trigFlag = (u32)scr[2];
                if (trigFlag == 0 || trigFlag == 100 || CheckFlag((int)trigFlag))
                    match = 1;
            }
        }

        if (match)
        {
            const EventScr * ev = (const EventScr *)scr[1];
            if (flag != 0)
                SetFlag(flag);
            if (ev != NULL && (uintptr_t)ev != EVENT_NOSCRIPT)
                RunEventScript(ev);
            fired++;
        }

        scr += 3;
    }
    return fired;
}

void StartArmoryScreen(struct Unit * u, const u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void CallEvent(const u16 * ev, u8 t) { (void)t; sCallEventCount++; sLastCalledEvent = ev; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { (void)m; }
void CallBattleQuoteEventInBattle(u16 m) { (void)m; }
void EventEngine_CreateBattle(const u16 * ev) { sLastBattleEvent = ev; }
const struct GMapNodeData gWMNodeData[NODE_MAX] = {
    [0] = { .encounters = GMAP_ENCOUNTERS_MONSTERS },
};
const u8 gWMMonsterSpawnLocations[1] = { 0 };
const u8 gWMMonsterSpawnsSize = 1;
int WMLoc_GetChapterId(int node) { return (node == 0) ? (int)gPlaySt.chapterIndex : -1; }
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
int GetConvoyItemSlot(int item) { (void)item; return -1; }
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

/* TEST-CH13-MAIN: Tana auto-join once, ration callback, Cormag old-guard flip, ruin seal + finite surge,
 * Baldric final death, REAL EventScr_GradoCh13_Ending bytecode + menu B-block/cancel/re-select/confirm + absence + SRAM */
static void RunTestCh13Wyverns(void)
{
    static const u16 kCh13ConfMsg[4] = {
        0,
        GRADO_MSG_SCN_CH13_CHOICE_WYVERN_SHIELD_CONFIRM,
        GRADO_MSG_SCN_CH13_CHOICE_WYVERN_ARMY_CONFIRM,
        GRADO_MSG_SCN_CH13_CHOICE_WYVERN_DISBAND_CONFIRM,
    };
    static const u16 kCh13DoneMsg[4] = {
        0,
        GRADO_MSG_SCN_CH13_CHOICE_WYVERN_SHIELD,
        GRADO_MSG_SCN_CH13_CHOICE_WYVERN_ARMY,
        GRADO_MSG_SCN_CH13_CHOICE_WYVERN_DISBAND,
    };
    u16 choice, val = 0;

    for (choice = GRADO_WYVERN_SHIELD; choice <= GRADO_WYVERN_DISBAND; choice++)
    {
        u32 goldBefore;
        struct Unit * ref;
        struct Unit * baldric;
        struct Unit * tana;

        ResetTestWorld(GRADO_CHAPTER_CH13, PLAY_FLAG_HARD, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH13) == &gGradoCh13Events);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH13, GRADO_RATION_FRONTIER);
        GradoCh13_InitOpeningState();
        EXPECT(sBonusLevelCalls > 0); /* Hard scaling applied */
        tana = GetUnitFromCharId(GRADO_CHAR_TANA);
        EXPECT(tana != NULL);
        EXPECT(CanUnitUseWeapon(tana, tana->items[0]) == TRUE); /* Silver Lance (A) */
        EXPECT(CanUnitUseWeapon(tana, tana->items[1]) == TRUE); /* Javelin (E) */
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL);
        EXPECT(GetItemIndex(baldric->items[0]) == ITEM_LANCE_SPEAR);
        EXPECT(baldric->ranks[ITYPE_LANCE] >= WPN_EXP_B);
        EXPECT(CanUnitUseWeapon(baldric, baldric->items[0]) == TRUE);
        EXPECT(GetUnitEquippedWeapon(baldric) == baldric->items[0]);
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

        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        baldric->state |= US_DEAD;
        GradoCh13_RecordOmen();

        /* Execute REAL EventScr_GradoCh13_Ending bytecode:
         * B blocked on main menu -> select wrong option (2=DISBAND) -> cancel confirm via B ->
         * re-select target choice -> confirm Yes -> EVBIT_MODIFY(0x1)->(0x0) -> MNC2(CH14)! */
        ResetEventTrace();
        PushMenuBPress();                    /* main menu blocks B */
        PushMenuSelect(2);                   /* pick DISBAND first */
        PushMenuBPress();                    /* cancel via confirm onBPress -> loops to LABEL(0x10) */
        PushMenuSelect((int)(choice - 1));   /* re-select target choice */
        PushMenuSelect(0);                   /* Confirm Yes */
        RunEventScript(gGradoCh13Events.endingSceneEvents);

        EXPECT(sMenuQueueHead == sMenuQueueTail);
        EXPECT(sMenuCallCount == 4);
        EXPECT(sMenuBBlockedCount == 1);
        EXPECT(sMenuBCancelCount == 1);
        EXPECT(sEvBitModifyLogCount == 2 && sEvBitModifyLog[0] == 1u && sEvBitModifyLog[1] == 0u);
        EXPECT(TraceHasText(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_DISBAND_CONFIRM));
        EXPECT(TraceHasText(kCh13ConfMsg[choice]));
        EXPECT(TraceHasText(kCh13DoneMsg[choice]));
        EXPECT(TraceHasText(GRADO_MSG_SCN_CH13_END_01));
        EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH14);

        /* Later Cormag retirement must NEVER rewrite committed choice! */
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH13, 1);
        GradoCh13_ApplyWyvernChoice(GRADO_WYVERN_DISBAND);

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

    /* At-event Cormag absence through REAL EventScr_GradoCh13_Ending skips menu & substitutes DISBAND_MIN */
    ResetTestWorld(GRADO_CHAPTER_CH13, 0, 1);
    GradoCh13_InitOpeningState();
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH13, 1);
    ResetEventTrace();
    RunEventScript(gGradoCh13Events.endingSceneEvents);
    EXPECT(sMenuCallCount == 0);
    EXPECT(TraceHasText(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_DISBAND));
    EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH14);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_WYVERN_DISBAND);

    /* Finding 1 (4936952062): Negative control + earlier-appearance preservation for Baldric's lance rank:
     *   - Raw native-style load of Baldric (WPN_EXP_C) with Spear (WPN_EXP_B, autolevel=FALSE) cannot equip!
     *   - CH-13 loader raises ONLY CH-13 Baldric to WPN_EXP_B so CanUnitUseWeapon returns TRUE.
     *   - Earlier CH-03 & CH-07 appearances keep WPN_EXP_C untouched and still equip Steel Lance / Javelin. */
    {
        static const struct UnitDefinition kRawCh13Baldric[] = {
            { .charIndex = GRADO_CHAR_BALDRIC, .classIndex = CLASS_WYVERN_LORD, .allegiance = FACTION_ID_RED,
              .level = 13, .xPosition = 14, .yPosition = 2, .items = { ITEM_LANCE_SPEAR, ITEM_ORIONSBOLT } },
            { 0 },
        };
        struct Unit * baldric;

        ResetTestWorld(GRADO_CHAPTER_CH13, 0, 1);
        EXPECT(sTestCharData[GRADO_CHAR_BALDRIC].baseRanks[ITYPE_LANCE] == WPN_EXP_C);
        LoadUnits(kRawCh13Baldric);
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL && baldric->ranks[ITYPE_LANCE] == WPN_EXP_C);
        EXPECT(CanUnitUseWeapon(baldric, baldric->items[0]) == FALSE);
        EXPECT(GetUnitEquippedWeapon(baldric) == 0);

        ResetTestWorld(CHAPTER_L_3, 0, 1);
        GradoCh03_InitOpeningState();
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL && baldric->ranks[ITYPE_LANCE] == WPN_EXP_C);
        EXPECT(CanUnitUseWeapon(baldric, baldric->items[0]) == TRUE);

        ResetTestWorld(GRADO_CHAPTER_CH07, 0, 1);
        GradoCh07_InitOpeningState();
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL && baldric->ranks[ITYPE_LANCE] == WPN_EXP_C);
        EXPECT(CanUnitUseWeapon(baldric, baldric->items[0]) == TRUE);
        EXPECT(CanUnitUseWeapon(baldric, baldric->items[1]) == TRUE);
    }

    /* Finding 2 (4936952119): Occupancy-aware CH-13 surge placement preserving Hard difficulty scaling:
     *   - Turn-4 gargoyle stays on (12,3), Amelia occupies (11,3), wall blocks (12,2).
     *   - Turn-7 surge MUST NOT overlap (12,3), (11,3), or impassable (12,2), AND still receives Hard bonus levels!
     *   - Also verify Turn-4 surge shifts cleanly when (12,3) is already occupied by a player unit. */
    {
        struct Unit * amelia;
        struct Unit * monsters[4] = { NULL, NULL, NULL, NULL };
        int mCount = 0, i, j, bonusBeforeT4, bonusAfterT4, bonusAfterT7;

        ResetTestWorld(GRADO_CHAPTER_CH13, PLAY_FLAG_HARD, 1);
        GradoCh13_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        amelia->xPos = 17; amelia->yPos = 3;
        gBmMapTerrain[2][18] = 0x1A; /* TERRAIN_WALL_REGULAR */

        bonusBeforeT4 = sBonusLevelCalls;
        GradoCh13_SpawnFiniteSurge(4);
        bonusAfterT4 = sBonusLevelCalls;
        EXPECT(bonusAfterT4 == bonusBeforeT4 + 1);
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH13_MONSTER) == 2);

        /* Keep Turn-4 gargoyle sitting on (12,3) and trigger unsealed Turn-7 surge! */
        GradoCh13_SpawnFiniteSurge(7);
        bonusAfterT7 = sBonusLevelCalls;
        EXPECT(bonusAfterT7 == bonusAfterT4 + 1); /* Hard scaling preserved on displaced Turn-7 surge */
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH13_MONSTER) == 3);

        for (i = FACTION_RED + 1; i < FACTION_PURPLE && mCount < 4; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH13_MONSTER)
                monsters[mCount++] = u;
        }
        EXPECT(mCount == 3);
        for (i = 0; i < mCount; i++)
        {
            EXPECT(!(monsters[i]->xPos == 17 && monsters[i]->yPos == 3)); /* never overlaps Amelia */
            EXPECT(!(monsters[i]->xPos == 18 && monsters[i]->yPos == 2)); /* never spawns on wall */
            for (j = i + 1; j < mCount; j++)
                EXPECT(!(monsters[i]->xPos == monsters[j]->xPos && monsters[i]->yPos == monsters[j]->yPos));
        }
        /* Turn-4 gargoyle took (18,3), Turn-7 gargoyle displaced to free walkable neighbor (e.g. (19,3)). */
        EXPECT(monsters[1]->xPos == 18 && monsters[1]->yPos == 3);
        EXPECT(!(monsters[2]->xPos == 18 && monsters[2]->yPos == 3));
        EXPECT(abs(monsters[2]->xPos - 18) + abs(monsters[2]->yPos - 3) == 1);

        /* Pre-occupied (18,3) by Amelia on Turn 4 also shifts Turn-4 gargoyle cleanly. */
        ResetTestWorld(GRADO_CHAPTER_CH13, PLAY_FLAG_HARD, 1);
        GradoCh13_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        amelia->xPos = 18; amelia->yPos = 3;
        GradoCh13_SpawnFiniteSurge(4);
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH13_MONSTER) == 2);
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH13_MONSTER)
                EXPECT(!(u->xPos == 18 && u->yPos == 3));
        }
    }
}

/* TEST-CH14-MAIN: SALTROAD hostility callback, Lund forgery exposure, REAL Ocean Seal chest GIVEITEMTO,
 * REAL EventScr_GradoCh14_Ending bytecode + cancel-via-No/re-select/confirm + SRAM */
static void RunTestCh14Village(void)
{
    static const u16 kCh14ConfMsg[4] = {
        0,
        GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_SELF_CONFIRM,
        GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_GARRISON_CONFIRM,
        GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_MEDIATE_CONFIRM,
    };
    static const u16 kCh14DoneMsg[4] = {
        0,
        GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_SELF,
        GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_GARRISON,
        GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_MEDIATE,
    };
    u16 choice, val = 0;

    for (choice = GRADO_VILLAGE_SELF; choice <= GRADO_VILLAGE_MEDIATE; choice++)
    {
        u32 goldBefore;
        struct Unit * amelia;

        ResetTestWorld(GRADO_CHAPTER_CH14, 0, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH14) == &gGradoCh14Events);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH14, (choice == GRADO_VILLAGE_SELF) ? GRADO_SALTROAD_SUPPRESS : GRADO_SALTROAD_AUTONOMY);
        GradoCh14_InitOpeningState();
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH14_RESTORATIONIST) == (choice == GRADO_VILLAGE_SELF ? 3 : 2));

        /* Scripted Ocean Seal chest executed via REAL EventScr bytecode + GIVEITEMTO */
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        gActiveUnit = amelia;
        StartAvailableChestTileEvent(21, 2);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh14_ChestOceanSeal);
        ResetEventTrace();
        RunEventScript(EventScr_GradoCh14_ChestOceanSeal);
        EXPECT(sGivenItemCount == 1 && GetItemIndex(sGivenItems[0]) == ITEM_OCEANSEAL);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH14_CHEST, GRADO_CHAPTER_CH14, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh14_VisitVillage();
        GradoCh14_VisitVillage();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 800);

        GetUnitFromCharId(GRADO_CHAR_BOSS_CH14_VOSK)->state |= US_DEAD;

        /* Execute REAL EventScr_GradoCh14_Ending bytecode with B-block + Cancel via No + Re-select + Confirm Yes */
        ResetEventTrace();
        PushMenuBPress();                    /* main menu blocks B */
        PushMenuSelect(1);                   /* pick GARRISON first */
        PushMenuSelect(1);                   /* Confirm No -> loops back to LABEL(0x10) */
        PushMenuSelect((int)(choice - 1));   /* re-select target choice */
        PushMenuSelect(0);                   /* Confirm Yes */
        RunEventScript(gGradoCh14Events.endingSceneEvents);

        EXPECT(sMenuQueueHead == sMenuQueueTail);
        EXPECT(sMenuCallCount == 4);
        EXPECT(sMenuBBlockedCount == 1);
        EXPECT(sEvBitModifyLogCount == 2 && sEvBitModifyLog[0] == 1u && sEvBitModifyLog[1] == 0u);
        EXPECT(TraceHasText(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_GARRISON_CONFIRM));
        EXPECT(TraceHasText(kCh14ConfMsg[choice]));
        EXPECT(TraceHasText(kCh14DoneMsg[choice]));
        EXPECT(TraceHasText(GRADO_MSG_SCN_CH14_END_01));
        EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH15);
        GradoCh14_ApplyVillageChoice(GRADO_VILLAGE_SELF); /* idempotent */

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

/* TEST-CH15-MAIN + TEST-CHOICE-DUAL:
 *   1. ALL 3x3 = 9 independent MED x DATA pairs through REAL EventScr_GradoCh15_MidNegotiation (Turn 2)
 *      + REAL providers/bmmenu.c::VendorCommandUsability on (4,2) for FULL/LIMITED/REFUSE
 *      + REAL EventScr_GradoCh15_Ending (no double-prompt, MNC2(CH16)) + SRAM!
 *   2. Direct EventScr_GradoCh15_Ending fallback path (Turn-1 clear without prior mid-chapter negotiation).
 *   3. Temple arrival AREA(0, 14..16, 4..6) for both direct envoy and rescue-carried envoy.
 *   4. Independent Natasha/Knoll at-event absence through REAL EventScr_GradoCh15_Ending bytecode.
 *   5. NEGATIVE escort failure (envoy dies -> battle defeat flag + AFEV post-action GameOver +
 *      Turn-9/DefeatAll/Seize Ending refusal -> EVFLAG_GAMEOVER, NO CLEAR, NO MNC2), plus
 *      full 8-turn deadline regression (goalWindowEndTurnNumber == 9, Turn 8 does NOT end, Turn 9 does)! */
static void RunTestCh15DualChoice(void)
{
    static const u16 kMedConfMsg[4] = {
        0,
        GRADO_MSG_SCN_CH15_CHOICE_MED_FULL_CONFIRM,
        GRADO_MSG_SCN_CH15_CHOICE_MED_LIMITED_CONFIRM,
        GRADO_MSG_SCN_CH15_CHOICE_MED_REFUSE_CONFIRM,
    };
    static const u16 kMedDoneMsg[4] = {
        0,
        GRADO_MSG_SCN_CH15_CHOICE_MED_FULL,
        GRADO_MSG_SCN_CH15_CHOICE_MED_LIMITED,
        GRADO_MSG_SCN_CH15_CHOICE_MED_REFUSE,
    };
    static const u16 kDataConfMsg[4] = {
        0,
        GRADO_MSG_SCN_CH15_CHOICE_DATA_SURRENDER_CONFIRM,
        GRADO_MSG_SCN_CH15_CHOICE_DATA_JOINT_CONFIRM,
        GRADO_MSG_SCN_CH15_CHOICE_DATA_RETAIN_CONFIRM,
    };
    static const u16 kDataDoneMsg[4] = {
        0,
        GRADO_MSG_SCN_CH15_CHOICE_DATA_SURRENDER,
        GRADO_MSG_SCN_CH15_CHOICE_DATA_JOINT,
        GRADO_MSG_SCN_CH15_CHOICE_DATA_RETAIN,
    };
    u16 med, data, val = 0;

    /* 1. Exhaustive 3x3 = 9 independent combinations through REAL Turn-2 MidNegotiation + Vendor + Ending! */
    for (med = GRADO_RAUSTEN_MED_FULL; med <= GRADO_RAUSTEN_MED_REFUSE; med++)
    {
        for (data = GRADO_RAUSTEN_DATA_SURRENDER; data <= GRADO_RAUSTEN_DATA_RETAIN; data++)
        {
            u32 goldBefore;
            u32 expectedMedBonus = (med == GRADO_RAUSTEN_MED_FULL) ? 1500u : 0u;
            struct Unit * amelia;
            int wrongMedIdx = (med == GRADO_RAUSTEN_MED_REFUSE) ? 0 : 2;
            int wrongDataIdx = (data == GRADO_RAUSTEN_DATA_SURRENDER) ? 2 : 0;

            ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
            ResetTestSram();
            EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH15) == &gGradoCh15Events);
            GradoCh15_InitOpeningState();
            EXPECT(GetUnitFromCharId(GRADO_CHAR_LARACHEL) != NULL && GetUnitFromCharId(GRADO_CHAR_DOZLA) != NULL);
            {
                struct Unit * lar = GetUnitFromCharId(GRADO_CHAR_LARACHEL);
                struct Unit * doz = GetUnitFromCharId(GRADO_CHAR_DOZLA);
                struct Unit * holk = GetUnitFromCharId(GRADO_CHAR_BOSS_CH15_HOLK);
                EXPECT(CanUnitUseStaff(lar, lar->items[0]) == TRUE);  /* Mend */
                EXPECT(CanUnitUseStaff(lar, lar->items[1]) == TRUE);  /* Restore */
                EXPECT(CanUnitUseWeapon(lar, lar->items[2]) == TRUE); /* Divine */
                EXPECT(CanUnitUseWeapon(doz, doz->items[0]) == TRUE); /* Battle Axe */
                EXPECT(CanUnitUseWeapon(holk, holk->items[0]) == TRUE);
                EXPECT(CanUnitUseWeapon(holk, holk->items[1]) == TRUE);
            }
            EXPECT(__wrap_GetAvailableTileEventCommand(21, 7) == TILE_COMMAND_SEIZE);

            /* Before negotiation, temple Vendor at (4,2) is open via real VendorCommandUsability! */
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            amelia->xPos = 4; amelia->yPos = 2; amelia->state &= ~US_HAS_MOVED;
            gActiveUnit = amelia;
            EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);

            /* Scripted Physic chest via REAL EventScr bytecode + GIVEITEMTO */
            StartAvailableChestTileEvent(20, 2);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh15_ChestPhysic);
            ResetEventTrace();
            RunEventScript(EventScr_GradoCh15_ChestPhysic);
            EXPECT(sGivenItemCount == 1 && GetItemIndex(sGivenItems[0]) == ITEM_STAFF_PHYSIC);

            /* Dispatch REAL Turn 2 Blue Phase MidNegotiation EventScr bytecode while envoy is still at spawn (6,5)
             * (alive-only check preserved for mid-chapter negotiation; ENVOY_SAFE remains 0 until temple arrival!). */
            goldBefore = gPlaySt.partyGoldAmount;
            ResetEventTrace();
            PushMenuBPress();                    /* MED main menu blocks B */
            PushMenuSelect(wrongMedIdx);         /* pick wrong MED */
            PushMenuBPress();                    /* cancel MED confirm via onBPress -> loops to LABEL(0x10) */
            PushMenuSelect((int)(med - 1));      /* re-select target MED */
            PushMenuSelect(0);                   /* Confirm MED Yes */
            PushMenuBPress();                    /* DATA main menu blocks B */
            PushMenuSelect(wrongDataIdx);        /* pick wrong DATA */
            PushMenuSelect(1);                   /* cancel DATA confirm via No -> loops to LABEL(0x20) */
            PushMenuSelect((int)(data - 1));     /* re-select target DATA */
            PushMenuSelect(0);                   /* Confirm DATA Yes */
            EXPECT(DispatchTurnEvents(GRADO_CHAPTER_CH15, 2, FACTION_BLUE) == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);

            EXPECT(sMenuQueueHead == sMenuQueueTail);
            EXPECT(sMenuCallCount == 8);
            EXPECT(sMenuBBlockedCount == 2);
            EXPECT(sMenuBCancelCount == 1);
            EXPECT(sEvBitModifyLogCount == 4
                && sEvBitModifyLog[0] == 1u && sEvBitModifyLog[1] == 0u
                && sEvBitModifyLog[2] == 1u && sEvBitModifyLog[3] == 0u);
            EXPECT(TraceHasText(GRADO_MSG_SCN_CH15_CHOICE_MED_PROMPT));
            EXPECT(TraceHasText(kMedConfMsg[wrongMedIdx + 1]));
            EXPECT(TraceHasText(kMedConfMsg[med]));
            EXPECT(TraceHasText(kMedDoneMsg[med]));
            EXPECT(TraceHasText(GRADO_MSG_SCN_CH15_CHOICE_DATA_PROMPT));
            EXPECT(TraceHasText(kDataConfMsg[wrongDataIdx + 1]));
            EXPECT(TraceHasText(kDataConfMsg[data]));
            EXPECT(TraceHasText(kDataDoneMsg[data]));
            EXPECT(gPlaySt.partyGoldAmount == goldBefore + expectedMedBonus);

            /* REAL VendorCommandUsability on (4,2) during active post-choice CH-15 window! */
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_SHOP_OPEN, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID
                && val == (med == GRADO_RAUSTEN_MED_REFUSE ? 0 : 1));
            amelia->xPos = 4; amelia->yPos = 2; amelia->state &= ~US_HAS_MOVED;
            gActiveUnit = amelia;
            EXPECT(VendorCommandUsability(NULL, 0) == (med == GRADO_RAUSTEN_MED_REFUSE ? MENU_DISABLED : MENU_ENABLED));

            /* Later retirement of BOTH Natasha & Knoll MUST NOT rewrite either committed choice! */
            GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH15, 1);
            GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH15, 1);
            GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_LIMITED);
            GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_JOINT);

            /* Escort envoy to temple hall (15,5) before Turn-9 (8-turn) / Ending! */
            {
                struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
                envoy->xPos = 21; envoy->yPos = 7;
                gActiveUnit = envoy;
                ResetEventTrace();
                EXPECT(DispatchMiscWaitEvents(GRADO_CHAPTER_CH15) >= 1);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            }

            /* REAL EventScr_GradoCh15_Ending with envoy arrived at temple: skips already-committed menus, clears & MNC2(CH16)! */
            ResetEventTrace();
            RunEventScript(gGradoCh15Events.endingSceneEvents);
            EXPECT(sMenuCallCount == 0);
            EXPECT(sGameOverCalls == 0 && !CheckFlag(EVFLAG_GAMEOVER));
            EXPECT(TraceHasText(GRADO_MSG_SCN_CH15_END_01));
            EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH16);

            WriteGameSave(SAVE_ID_GAME0);
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            {
                struct GradoStateLoadDiagnostic diag;
                EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
                EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == med);
                EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == data);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            }
        }
    }

    /* 2. Temple hall arrival via REAL miscBasedEvents AREA(0, 14..16, 4..6) with rescue-carried envoy! */
    {
        struct Unit * carrier;
        struct Unit * envoy;
        ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        carrier = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        carrier->state |= US_RESCUING;
        carrier->rescue = envoy->index;
        envoy->state |= US_RESCUED;
        envoy->rescue = carrier->index;
        carrier->xPos = 21; carrier->yPos = 7;
        gActiveUnit = carrier;
        EXPECT(GradoCh15_IsEnvoyAtTemple() == TRUE);

        ResetEventTrace();
        PushMenuSelect(2); PushMenuSelect(0); /* MED = REFUSE */
        PushMenuSelect(1); PushMenuSelect(0); /* DATA = JOINT */
        EXPECT(DispatchMiscWaitEvents(GRADO_CHAPTER_CH15) >= 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_REFUSE);
        carrier->xPos = 4; carrier->yPos = 2; carrier->state &= ~US_HAS_MOVED;
        gActiveUnit = carrier;
        EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED);
    }

    /* 3. Independent at-event absence through REAL EventScr_GradoCh15_Ending (envoy arrived at temple):
     *    Natasha retired ONLY -> skips MED menu, commits LIMITED + NATASHA_ABSENT=1; Knoll still runs DATA menu -> RETAIN! */
    ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
    GradoCh15_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->xPos = 21;
    GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->yPos = 7;
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH15, 1);
    ResetEventTrace();
    PushMenuSelect(2); PushMenuSelect(0); /* DATA = RETAIN */
    RunEventScript(gGradoCh15Events.endingSceneEvents);
    EXPECT(sMenuCallCount == 2); /* ONLY DATA menu + DATA confirm */
    EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH16);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_LIMITED);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_RETAIN);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* 4. Independent at-event absence through REAL EventScr_GradoCh15_Ending (envoy arrived at temple):
     *    Knoll retired ONLY -> Natasha still runs MED menu -> FULL; skips DATA menu, commits JOINT + KNOLL_ABSENT=1! */
    ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
    GradoCh15_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->xPos = 21;
    GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->yPos = 7;
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH15, 1);
    ResetEventTrace();
    PushMenuSelect(0); PushMenuSelect(0); /* MED = FULL */
    RunEventScript(gGradoCh15Events.endingSceneEvents);
    EXPECT(sMenuCallCount == 2); /* ONLY MED menu + MED confirm */
    EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH16);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_FULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_JOINT);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* 5. Finding 3 (4936952200) + Round-3 Finding 1 (4937676426):
     *    Defense objective displays goalWindowEndTurnNumber - 1 (src/player_interface.c:1616,1642),
     *    so "8 turns" requires goalWindowEndTurnNumber == 9 and ending turn event at blue Turn 9!
     *    (a) Mid-chapter negotiation (Turn 2) still works (alive-only check preserved);
     *    (b) Seize at (15,5) is hidden via UnitActionMenu_CanSeize until envoy arrives;
     *    (c) DefeatAll (EVFLAG_DEFEAT_ALL) does NOT end early, record SAFE/CLEAR, or advance;
     *        once envoy reaches temple hall (15,5), DefeatAll immediately completes & advances to CH-16!
     *    (d) Turn 8 does NOT end the chapter (full 8th player phase allowed); Turn 9 expiration
     *        without arrival triggers GameOver (NO SAFE, NO CLEAR, NO MNC2), while Turn 9 with
     *        envoy arrived completes the chapter & advances to CH-16!
     *    (e) Direct GradoCh15_RecordClear() without arrival refuses to record SAFE or CLEAR! */
    {
        struct Unit * amelia;
        struct Unit * envoy;
        const struct ROMChapterData * ch15Data = GetROMChapterStruct(GRADO_CHAPTER_CH15);

        EXPECT(ch15Data != NULL);
        EXPECT(ch15Data->goalWindowDataType == GOAL_TYPE_DEFENSE);
        EXPECT(ch15Data->goalWindowEndTurnNumber == 9);
        EXPECT(ch15Data->goalWindowEndTurnNumber - 1 == 8);

        /* (a)+(b)+(c): Alive unescorted envoy on DefeatAll path, then arrives at temple to win */
        ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL && envoy->xPos == 6 && envoy->yPos == 7 && GradoCh15_IsEnvoyAlive() == TRUE);
        EXPECT(GradoCh15_HasEnvoyArrivedAtTemple() == FALSE);

        /* Mid-chapter Turn-2 negotiation works while envoy is alive at spawn (6,5). */
        ResetEventTrace();
        PushMenuSelect(1); PushMenuSelect(0); /* MED = LIMITED */
        PushMenuSelect(1); PushMenuSelect(0); /* DATA = JOINT */
        EXPECT(DispatchTurnEvents(GRADO_CHAPTER_CH15, 2, FACTION_BLUE) == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);

        /* Seize is unavailable while envoy is still unescorted at (6,5). */
        amelia->xPos = 21; amelia->yPos = 7; amelia->state &= ~US_HAS_MOVED;
        gActiveUnit = amelia;
        EXPECT(UnitActionMenu_CanSeize(NULL, 0) == MENU_NOTSHOWN);

        /* DefeatAll with alive-but-unescorted envoy MUST NOT clear, set EVFLAG_WIN, GameOver, or advance! */
        SetFlag(EVFLAG_DEFEAT_ALL);
        ResetEventTrace();
        DispatchMiscWaitEvents(GRADO_CHAPTER_CH15);
        EXPECT(!CheckFlag(EVFLAG_WIN));
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(sGameOverCalls == 0);
        EXPECT(sMnc2Count == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);

        /* Now escort the envoy into temple hall (21,7): Seize unlocks and DefeatAll completes & advances! */
        envoy->xPos = 21; envoy->yPos = 7;
        EXPECT(UnitActionMenu_CanSeize(NULL, 0) == MENU_ENABLED);
        gActiveUnit = envoy;
        ResetEventTrace();
        DispatchMiscWaitEvents(GRADO_CHAPTER_CH15);
        EXPECT(sGameOverCalls == 0 && !CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH16);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        /* (d1): Turn 8 MUST NOT end CH-15 (unescorted envoy still gets 8th player phase);
         *       Turn 9 expiration with alive-but-unescorted envoy at (6,5) -> GameOver, NO SAFE/CLEAR/MNC2! */
        ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL && envoy->xPos == 6 && envoy->yPos == 7 && GradoCh15_IsEnvoyAlive() == TRUE);
        ResetEventTrace();
        EXPECT(DispatchTurnEvents(GRADO_CHAPTER_CH15, 8, FACTION_BLUE) == 0);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(!CheckFlag(EVFLAG_WIN));
        EXPECT(sGameOverCalls == 0);
        EXPECT(sMenuCallCount == 0);
        EXPECT(sMnc2Count == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);

        EXPECT(DispatchTurnEvents(GRADO_CHAPTER_CH15, 9, FACTION_BLUE) == 1);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(!CheckFlag(EVFLAG_WIN));
        EXPECT(sGameOverCalls == 1);
        EXPECT(sMenuCallCount == 0);
        EXPECT(sMnc2Count == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);

        /* (d2): Even when envoy has already reached temple (15,5), Turn 8 does NOT end early,
         *       and Turn 9 completes the chapter & advances to CH-16! */
        ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        envoy->xPos = 21; envoy->yPos = 7;
        ResetEventTrace();
        EXPECT(DispatchTurnEvents(GRADO_CHAPTER_CH15, 8, FACTION_BLUE) == 0);
        EXPECT(sMnc2Count == 0 && !CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        PushMenuSelect(1); PushMenuSelect(0); /* MED = LIMITED */
        PushMenuSelect(1); PushMenuSelect(0); /* DATA = JOINT */
        EXPECT(DispatchTurnEvents(GRADO_CHAPTER_CH15, 9, FACTION_BLUE) == 1);
        EXPECT(sGameOverCalls == 0 && !CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == GRADO_CHAPTER_CH16);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        /* (e): Direct GradoCh15_RecordClear() with alive-but-unescorted envoy refuses SAFE/CLEAR! */
        ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        ClearFlag(EVFLAG_GAMEOVER);
        GradoCh15_RecordClear();
        EXPECT(CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    }

    /* 6. NEGATIVE ESCORT FAILURE (4936252471): envoy dies -> EVFLAG_GAMEOVER, NO clear, NO advance to CH-16! */
    {
        struct Unit * envoy;
        ResetTestWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL);

        /* (a) Battle defeat-talk entry sets EVFLAG_GAMEOVER */
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_CH15_ENVOY) == TRUE);
        DisplayDefeatTalkForPid(GRADO_CHAR_CH15_ENVOY);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh15_GameOverEnvoy);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER));

        /* (b) Post-action AFEV detects dead envoy and triggers GameOver even if EVFLAG_GAMEOVER was cleared */
        ClearFlag(EVFLAG_GAMEOVER);
        envoy->state |= US_DEAD;
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        ResetEventTrace();
        DispatchMiscWaitEvents(GRADO_CHAPTER_CH15);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(!CheckFlag(EVFLAG_WIN));
        EXPECT(sGameOverCalls >= 1);

        /* (c) Turn-9 / DefeatAll / Seize Ending with dead envoy REFUSES victory and NEVER executes MNC2! */
        ClearFlag(EVFLAG_GAMEOVER);
        SetFlag(EVFLAG_WIN);
        ResetEventTrace();
        RunEventScript(gGradoCh15Events.endingSceneEvents);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(!CheckFlag(EVFLAG_WIN));
        EXPECT(sGameOverCalls == 1);
        EXPECT(sMenuCallCount == 0);
        EXPECT(sMnc2Count == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    }
}

/* TEST-CH16-MAIN: Prior WYVERN/MED/DATA consequences, REAL Turn4Quake bytecode (EARTHQUAKE_START/END,
 * real struct MapChange fissures via TILECHANGE(0/1), GRADO_BG_IMPERIAL_TOMB Phantom City reveal),
 * TRUE western evacuation (all 4 cases: un-evacuated not counted, rescued carrier unlink, repeatable
 * AREA on same turn after ordinary blue unit, idempotent RecordClear), Weiss defeat, Suspend + SRAM */
static void RunTestCh16SouthernFissure(void)
{
    u16 val = 0;
    u32 goldBefore;
    struct Unit * evac[3] = { NULL, NULL, NULL };
    struct Unit * amelia;
    struct Unit * cormag;
    struct Unit * duessel;
    struct Unit * tana;
    int i, found = 0;

    ResetTestWorld(GRADO_CHAPTER_CH16, 0, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH16) == &gGradoCh16Events);
    GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH16, GRADO_WYVERN_SHIELD);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH16, GRADO_RAUSTEN_MED_FULL);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH16, GRADO_RAUSTEN_DATA_RETAIN);

    /* Load Cormag/Duessel/Tana alongside opening state so we can test carrier rescue-transport & ordinary blue exit! */
    LoadUnits(gGradoCh16Events.playerUnitsInNormal);
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh16_InitOpeningState();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500); /* STATE-WYVERN == SHIELD bonus */
    for (i = FACTION_GREEN + 1; i < FACTION_RED && found < 3; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE)
            evac[found++] = u;
    }
    EXPECT(found == 3 && evac[0]->maxHP == 26); /* STATE-RAUSTEN-MED == FULL */
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH16_FISSURE_FOE) == 3); /* DATA == RETAIN spawns extra Gorgon! */

    /* Verify REAL struct MapChange fissure + chest + CH-13..15 village/chest entries! */
    {
        const struct MapChange * mc = (const struct MapChange *)GetChapterMapChangesPointer(GRADO_CHAPTER_CH16);
        const struct MapChange * mc13 = (const struct MapChange *)GetChapterMapChangesPointer(GRADO_CHAPTER_CH13);
        const struct MapChange * mc14 = (const struct MapChange *)GetChapterMapChangesPointer(GRADO_CHAPTER_CH14);
        const struct MapChange * mc15 = (const struct MapChange *)GetChapterMapChangesPointer(GRADO_CHAPTER_CH15);
        EXPECT(mc != NULL);
        EXPECT(mc[0].id == 0 && mc[0].xOrigin == 11 && mc[0].yOrigin == 7 && mc[0].xSize == 2 && mc[0].ySize == 1);
        EXPECT(((const u16 *)mc[0].data)[0] == 0x005Cu && ((const u16 *)mc[0].data)[1] == 0x005Cu);
        EXPECT(mc[1].id == 1 && mc[1].xOrigin == 11 && mc[1].yOrigin == 9 && mc[1].xSize == 2 && mc[1].ySize == 1);
        EXPECT(((const u16 *)mc[1].data)[0] == 0x005Cu && ((const u16 *)mc[1].data)[1] == 0x005Cu);
        EXPECT(mc[2].id == 2 && mc[2].xOrigin == 22 && mc[2].yOrigin == 14 && mc[2].xSize == 1 && mc[2].ySize == 1);
        EXPECT(((const u16 *)mc[2].data)[0] == 0x0004u);
        EXPECT(mc[3].id == -1);
        EXPECT(mc13 != NULL && mc13[0].id == 0 && mc13[0].xOrigin == 1 && mc13[0].yOrigin == 0 && mc13[0].xSize == 3 && mc13[0].ySize == 3);
        EXPECT(mc13[1].id == 1 && mc13[1].xOrigin == 2 && mc13[1].yOrigin == 2 && mc13[1].ySize == 1 && mc13[2].id == -1);
        EXPECT(mc14 != NULL && mc14[0].id == 0 && mc14[0].xOrigin == 1 && mc14[0].yOrigin == 14 && mc14[0].xSize == 3 && mc14[0].ySize == 2);
        EXPECT(mc14[1].id == 1 && mc14[1].xOrigin == 2 && mc14[1].yOrigin == 15 && mc14[1].ySize == 1);
        EXPECT(mc14[2].id == 2 && mc14[2].xOrigin == 21 && mc14[2].yOrigin == 2 && ((const u16 *)mc14[2].data)[0] == 0x0100u && mc14[3].id == -1);
        EXPECT(mc15 != NULL && mc15[0].id == 0 && mc15[0].xOrigin == 20 && mc15[0].yOrigin == 2 && ((const u16 *)mc15[0].data)[0] == 0x0100u && mc15[1].id == -1);
    }

    /* Execute REAL Turn 4 Quake & Phantom City Reveal EventScr bytecode! */
    GradoCh16_ForecastQuake();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 12; amelia->yPos = 8; amelia->curHP = 3;
    ResetEventTrace();
    EXPECT(DispatchTurnEvents(GRADO_CHAPTER_CH16, 4, FACTION_BLUE) >= 1);
    EXPECT(sQuakeStartCount == 1 && sQuakeDirection == 0 && sQuakePlaySe == 1);
    EXPECT(sQuakeEndCount == 1 && sQuakeActive == 0 && sStallTotal >= 60);
    EXPECT(TraceHasTileChange(0) && TraceHasTileChange(1));
    EXPECT(sTestBmMapBaseTiles[7][11] == 0x005Cu && sTestBmMapBaseTiles[7][12] == 0x005Cu);
    EXPECT(sTestBmMapBaseTiles[9][11] == 0x005Cu && sTestBmMapBaseTiles[9][12] == 0x005Cu);
    EXPECT(TraceHasBg(GRADO_BG_IMPERIAL_TOMB));
    EXPECT(TraceHasText(GRADO_MSG_SCN_CH16_CITY_REVEALED));
    EXPECT(sCleanCount == 1);
    EXPECT(amelia->curHP == 1); /* non-lethal floor */
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_CITY_REVEALED, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Armory (non-blue clears flag; blue claims) + scripted vault chest via REAL bytecode + GIVEITEMTO */
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_WEISS);
    SetFlag(EVFLAG_TMP(22));
    GradoCh16_ClaimArmory();
    EXPECT(gEventSlots[EVT_SLOT_C] == 0 && !CheckFlag(EVFLAG_TMP(22)));
    gActiveUnit = amelia;
    GradoCh16_ClaimArmory();
    EXPECT(gEventSlots[EVT_SLOT_C] == 1);
    StartAvailableChestTileEvent(22, 14);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh16_ChestVault);
    ResetEventTrace();
    RunEventScript(EventScr_GradoCh16_ChestVault);
    EXPECT(sGivenItemCount == 1 && GetItemIndex(sGivenItems[0]) == ITEM_LANCE_BRIGHTLANCE);
    EXPECT(GetItemType(sGivenItems[0]) == ITYPE_LANCE);
    EXPECT(CanUnitUseWeapon(amelia, sGivenItems[0]) == TRUE);
    EXPECT(IsItemEffectiveAgainst(sGivenItems[0], GetUnitFromCharId(GRADO_CHAR_CH16_FISSURE_FOE)) == TRUE);

    /* TRUE EVACUATION CASE (a): 3 surviving un-evacuated squads still on map MUST NOT be counted! */
    EXPECT(GradoCh16_CountEvacuated() == 0);

    /* TRUE EVACUATION CASE (b): Blue carrier (Cormag) carrying rescued squad #1 steps on (1,6) ->
     * REAL miscBasedEvents AREA(0, ...) unlinks BOTH rescue links, removes squad #1, increments EVAC 0->1! */
    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    tana = GetUnitFromCharId(GRADO_CHAR_TANA);
    EXPECT(cormag != NULL && duessel != NULL && tana != NULL);
    cormag->state |= US_RESCUING;
    cormag->rescue = evac[0]->index;
    evac[0]->state |= US_RESCUED;
    evac[0]->rescue = cormag->index;
    cormag->xPos = 1; cormag->yPos = 8;
    gActiveUnit = cormag;
    ResetEventTrace();
    EXPECT(DispatchMiscWaitEvents(GRADO_CHAPTER_CH16) == 1);
    EXPECT((cormag->state & US_RESCUING) == 0 && cormag->rescue == 0);
    EXPECT(evac[0]->pCharacterData == NULL);
    EXPECT(GradoCh16_CountEvacuated() == 1);
    EXPECT(TraceHasText(GRADO_MSG_SCN_CH16_EVAC_DONE));

    /* Mid-chapter WriteSuspendSave + ReadSuspendSave round-trip (via GradoState_LoadNativeSave)! */
    {
        struct GradoStateLoadDiagnostic diag;
        u32 susGold = gPlaySt.partyGoldAmount;
        gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
        WriteGameSave(SAVE_ID_GAME0);
        WriteSuspendSave(SAVE_ID_SUSPEND);
        memset(&gPlaySt, 0, sizeof(gPlaySt));
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        InitUnits();
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(gPlaySt.chapterIndex == GRADO_CHAPTER_CH16 && gPlaySt.partyGoldAmount == susGold);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_QUAKE_WARN, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_CITY_REVEALED, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_FULL);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_RETAIN);
        /* Re-acquire unit pointers after real Suspend restore! */
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        tana = GetUnitFromCharId(GRADO_CHAR_TANA);
        found = 0;
        for (i = FACTION_GREEN + 1; i < FACTION_RED && found < 2; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE)
                evac[found++] = u;
        }
        EXPECT(found == 2); /* 2 squads remain on map */
    }

    /* TRUE EVACUATION CASE (c): Ordinary non-carrying blue unit (Duessel) stepping onto (1,6) MUST NOT
     * block a second carrier (Tana) OR Amelia from escaping on the SAME turn (no flag reset)! */
    duessel->xPos = 1; duessel->yPos = 8;
    gActiveUnit = duessel;
    ResetEventTrace();
    EXPECT(DispatchMiscWaitEvents(GRADO_CHAPTER_CH16) == 1);
    EXPECT(GradoCh16_CountEvacuated() == 1); /* unchanged */
    EXPECT(!TraceHasText(GRADO_MSG_SCN_CH16_EVAC_DONE) && sMnc2Count == 0);

    /* Same turn: second carrier (Tana) transports squad #2 onto (1,4) -> EVAC 1->2! */
    tana->state |= US_RESCUING;
    tana->rescue = evac[0]->index;
    evac[0]->state |= US_RESCUED;
    evac[0]->rescue = tana->index;
    tana->xPos = 1; tana->yPos = 6;
    gActiveUnit = tana;
    ResetEventTrace();
    EXPECT(DispatchMiscWaitEvents(GRADO_CHAPTER_CH16) == 1);
    EXPECT((tana->state & US_RESCUING) == 0 && tana->rescue == 0);
    EXPECT(evac[0]->pCharacterData == NULL);
    EXPECT(GradoCh16_CountEvacuated() == 2); /* squad #3 is still alive on map, NOT counted! */

    /* Core-axis defeat-talk gate works on CH-16! */
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_DUESSEL) == TRUE);
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_NATASHA) == TRUE);
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_KNOLL) == TRUE);
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_CORMAG) == TRUE);

    /* Final Weiss defeat + Same-turn Amelia escape at (1,8) triggers REAL EventScr_GradoCh16_Ending! */
    GetUnitFromCharId(GRADO_CHAR_WEISS)->state |= US_DEAD;
    SetFlag(EVFLAG_TMP(19)); /* Turn4Quake already occurred before Suspend */
    amelia->xPos = 1; amelia->yPos = 10;
    gActiveUnit = amelia;
    ResetEventTrace();
    EXPECT(DispatchMiscWaitEvents(GRADO_CHAPTER_CH16) == 1);
    EXPECT(TraceHasText(GRADO_MSG_SCN_CH16_END_01));
    EXPECT(sMnc2Count == 1 && sLastMnc2Chapter == CHAPTER_E_18);
    EXPECT(GradoCh16_CountEvacuated() == 2); /* 2 evacuated, 1 surviving un-evacuated -> strictly 2! */

    /* TRUE EVACUATION CASE (d): Repeated RecordClear / Ending NEVER double-counts or inflates EVAC! */
    GradoCh16_RecordClear();
    GradoCh16_RecordClear();
    RunEventScript(gGradoCh16Events.endingSceneEvents);
    EXPECT(GradoCh16_CountEvacuated() == 2);

    /* Distinguish lost vs surviving vs evacuated squads: 1 evacuated + 1 surviving + 1 dead -> strictly 1! */
    {
        struct Unit * sq[3] = { NULL, NULL, NULL };
        int k = 0;
        ResetTestWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoCh16_InitOpeningState();
        for (i = FACTION_GREEN + 1; i < FACTION_RED && k < 3; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE)
                sq[k++] = u;
        }
        EXPECT(k == 3);
        sq[0]->xPos = 1; sq[0]->yPos = 8;
        gActiveUnit = sq[0];
        GradoCh16_CheckWestEscape();       /* 1 evacuated */
        sq[1]->state |= US_DEAD;           /* 1 lost */
        /* sq[2] remains alive on map (un-evacuated) */
        GradoCh16_RecordClear();
        GradoCh16_RecordClear();
        EXPECT(GradoCh16_CountEvacuated() == 1);
    }

    /* Round-3 Finding 2 (4937676508): CH-16 Prep-screen save/reload must NOT double-award +500G!
     * FE8 preserves awarded gold and PLAY_FLAG_PREPSCREEN in WriteGameSave, clears chapter flags
     * (including EVFLAG_TMP(18)) on reload, replays EventScr_GradoCh16_Opening with PLAY_FLAG_PREPSCREEN
     * set, then clears PLAY_FLAG_PREPSCREEN on Prep exit before calling the post-Prep initializer. */
    {
        int cycle;
        struct GradoStateLoadDiagnostic diag;

        ResetTestWorld(GRADO_CHAPTER_CH16, 0, 1);
        ResetTestSram();
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH16, GRADO_WYVERN_SHIELD);
        gPlaySt.partyGoldAmount = 1000;

        /* Fresh entry: real EventScr_GradoCh16_Opening shows SCN-CH16-WYVERN-BONUS and pays +500G once. */
        ResetEventTrace();
        RunEventScript(gGradoCh16Events.beginningSceneEvents);
        EXPECT(gPlaySt.partyGoldAmount == 1500);
        EXPECT(CheckFlag(EVFLAG_TMP(18)));
        EXPECT(TraceHasText(GRADO_MSG_SCN_CH16_WYVERN_BONUS));
        {
            struct Unit * evac = GetUnitFromCharId(GRADO_CHAR_CH16_EVACUEE);
            EXPECT(evac != NULL && evac->ai1 == AI_A_06 && evac->ai2 == GRADO_AI_B_ESCORT_DEST
                && evac->ai_config == GRADO_AI_C_NO_RECOVERY);
        }

        for (cycle = 0; cycle < 2; cycle++)
        {
            int ui;
            /* Enter Prep screen -> FE8 sets PLAY_FLAG_PREPSCREEN and saves via WriteGameSave.
             * On host, WriteGameSavePackedUnit reads pClassData->number even for empty slots
             * whose prior ReadGameSave set pClassData = GetClassData(0) == NULL (BIOS-readable on GBA). */
            for (ui = 0; ui < 62; ui++)
            {
                if (gUnitArrayBlue[ui].pClassData == NULL)
                    gUnitArrayBlue[ui].pClassData = &sTestClassData[0];
            }
            gPlaySt.chapterStateBits |= PLAY_FLAG_PREPSCREEN;
            WriteGameSave(SAVE_ID_GAME0);

            /* Reload Prep save: FE8 clears chapter flags (wiping EVFLAG_TMP(18)) and replays opening. */
            memset(&gPlaySt, 0, sizeof(gPlaySt));
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
            InitUnits();
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT((gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN) != 0);
            EXPECT(!CheckFlag(EVFLAG_TMP(18)));
            EXPECT(gPlaySt.partyGoldAmount == 1500);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID
                && val == GRADO_WYVERN_SHIELD);

            /* Replay full EventScr_GradoCh16_Opening (pre-Prep skips & sets EVFLAG_TMP(18);
             * CommonPrep clears PLAY_FLAG_PREPSCREEN; post-Prep sees EVFLAG_TMP(18) and also skips!). */
            ResetEventTrace();
            RunEventScript(gGradoCh16Events.beginningSceneEvents);
            EXPECT(gPlaySt.partyGoldAmount == 1500);
            EXPECT(CheckFlag(EVFLAG_TMP(18)));
            EXPECT(!TraceHasText(GRADO_MSG_SCN_CH16_WYVERN_BONUS));
            EXPECT((gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN) == 0);
        }

        /* Negative control: STATE-WYVERN != SHIELD pays 0G and does NOT display SCN-CH16-WYVERN-BONUS. */
        ResetTestWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH16, GRADO_WYVERN_DISBAND);
        gPlaySt.partyGoldAmount = 1000;
        ResetEventTrace();
        RunEventScript(gGradoCh16Events.beginningSceneEvents);
        EXPECT(gPlaySt.partyGoldAmount == 1000);
        EXPECT(!TraceHasText(GRADO_MSG_SCN_CH16_WYVERN_BONUS));
    }

    /* Reload main SRAM check (using 2-evacuated clear state) */
    ResetTestWorld(GRADO_CHAPTER_CH16, 0, 1);
    ResetTestSram();
    GradoCh16_InitOpeningState();
    GradoCh16_TriggerAftershock();
    GradoCh16_EvacuateOneSquad(GetUnitFromCharId(GRADO_CHAR_CH16_EVACUEE));
    GradoCh16_EvacuateOneSquad(GetUnitFromCharId(GRADO_CHAR_CH16_EVACUEE));
    GetUnitFromCharId(GRADO_CHAR_WEISS)->state |= US_DEAD;
    GradoCh16_RecordClear();
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_WEISS_DOWN, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_CITY_REVEALED, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, &val) == GRADO_STATE_VALUE_VALID && val == 2);
    }
}

/* Chapter titles 0..17 (negative control 18 == FALSE), GetBattleMapKind story-mode boundary
 * through CH-16, GetChapterTitleWM world-map title routing, and chapter-selector metadata. */
extern int GradoNative_GetChapterTitleWM(struct PlaySt * chapterData);
extern u32 GradoNative_GetBattleMapKind(void);

static void RunTestChapterTitles(void)
{
    u32 buf[64 * 8];
    u32 id;
    unsigned ch;

    for (id = 0; id <= 17; id++)
        EXPECT(GradoChapterTitle_RenderToBuffer(buf, id) == TRUE);
    EXPECT(GradoChapterTitle_RenderToBuffer(buf, 22) == FALSE);

    /* Findings 4973185754 / 4973185799 / 4973185843: real provider coverage across CH-00..CH-16
     * (including direct CH-12 -> CH-13..CH-16 handoff without stock world-map clears). */
    for (ch = CHAPTER_L_PROLOGUE; ch <= GRADO_CHAPTER_CH16; ch++)
    {
        const struct ROMChapterData * rom = GetROMChapterStruct(ch);
        const struct ChapterEventGroup * ev = GetChapterEventDataPointer(ch);
        int wmTitle;

        ResetTestWorld((u8)ch, 0, 1);
        /* Leave gGMData in unvisited/skirmish-default state as after MNC2 direct progression. */
        gGMData.state.raw = GMAP_STATE_BIT0;
        EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);

        wmTitle = GetChapterTitleWM(&gPlaySt);
        EXPECT(wmTitle == (int)rom->chapTitleId);
        EXPECT(GradoChapterTitle_RenderToBuffer(buf, (u32)wmTitle) == TRUE);

        /* DebugToolsSelector_IsChapterAvailable() contract for all authored chapters. */
        EXPECT(rom != NULL && rom->internalName != NULL && rom->internalName[0] != '\0');
        EXPECT(rom->mapEventDataId != 0 && rom->chapTitleTextId != 0);
        EXPECT(ev != NULL && ev->playerUnitsInNormal != NULL && ev->beginningSceneEvents != NULL);
    }

    /* Explicit CH-13..CH-16 non-trivial proof: stock FE8 returns SKIRMISH / monster title 0x46
     * when world-map nodes are unvisited (as on direct MNC2 progression from CH-12 -> CH-13..16),
     * while Grado providers return STORY and the authored chapter title IDs (14..17). */
    for (ch = GRADO_CHAPTER_CH13; ch <= GRADO_CHAPTER_CH16; ch++)
    {
        ResetTestWorld((u8)ch, 0, 1);
        gGMData.state.raw = GMAP_STATE_BIT0;
        EXPECT(GradoNative_GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH);
        EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);
        EXPECT(GradoNative_GetChapterTitleWM(&gPlaySt) == 0x46);
        EXPECT(GetChapterTitleWM(&gPlaySt) == (int)GetROMChapterStruct(ch)->chapTitleId);
    }

    /* Explicit CH-16 check: GetChapterTitleWM returns titleId 17 ("The Southern Fissure"),
     * never stock Narube River monster title 0x46, while POSTGAME falls through to native 0x46. */
    ResetTestWorld(GRADO_CHAPTER_CH16, 0, 1);
    EXPECT(GetChapterTitleWM(&gPlaySt) == 17);
    gPlaySt.chapterStateBits |= PLAY_FLAG_POSTGAME;
    EXPECT(GetChapterTitleWM(&gPlaySt) == 0x46);

    /* Negative control: skirmish-capable chapter beyond GRADO_CHAPTER_CHFINAL falls through to native SKIRMISH. */
    ResetTestWorld(CHAPTER_I_9, 0, 1);
    gGMData.state.raw = GMAP_STATE_BIT0;
    EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH);
}

/* Emit a genuine native FE8 GameSave SRAM image (epoch 256, valid checksums & prior Grado
 * campaign flags) so check-m5-emulator can boot the real built primary ARM7TDMI ROM directly
 * into CH-13 or CH-15 in headless libmGBA without patching ROM or RAM. */
static void EmitNativeGameSaveSram(const char * chapterTag, const char * outPath)
{
    static const struct UnitDefinition kPartyCh13[] = {
        { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_CAVALIER_F,   .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 3, .yPosition = 9,  .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
        { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 4, .yPosition = 9,  .items = { ITEM_LANCE_KILLER, ITEM_VULNERARY } },
        { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 5, .yPosition = 9,  .items = { ITEM_LANCE_STEEL, ITEM_AXE_STEEL } },
        { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 6, .yPosition = 9,  .items = { ITEM_STAFF_MEND, ITEM_VULNERARY } },
        { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 3, .yPosition = 10, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
        { 0 },
    };
    u8 ch = (strcmp(chapterTag, "ch13") == 0) ? GRADO_CHAPTER_CH13 : GRADO_CHAPTER_CH15;
    struct GradoStateLoadDiagnostic diag;
    FILE * fp;

    ResetTestWorld(ch, PLAY_FLAG_PREPSCREEN, 1);
    gPlaySt.chapterModeIndex = CHAPTER_MODE_EIRIKA;
    gPlaySt.save_menu_type = 2;
    gPlaySt.config.textSpeed = 3;
    gPlaySt.config.gameSpeed = 1;
    gPlaySt.config.animationType = 1;
    gPlaySt.partyGoldAmount = 1000;
    ResetTestSram();
    memset(sTestSram, 0xFF, sizeof(sTestSram));
    {
        struct GlobalSaveInfo info;
        struct ExpansionSaveMeta meta;
        memset(&info, 0, sizeof(info));
        memcpy(info.name, "AGB-FE9", 8);
        info.magic32 = SAVEMAGIC32;
        info.magic16 = SAVEMAGIC16;
        info.last_game_save_id = SAVE_ID_GAME0;
        WriteGlobalSaveInfo(&info);
        BuildCurrentExpansionSaveMeta(&meta);
        WriteAndVerifySramFast(&meta, &gSram->expansionSaveMeta, sizeof(meta));
    }

    GradoState_WriteSymbol(GRADO_FLAG_CH00_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH01_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH02_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, GRADO_STATE_NO_CHAPTER, GRADO_LEGITIMACY_CENTRAL);
    GradoState_WriteSymbol(GRADO_FLAG_CH03_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH04_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH05_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_STATE_NO_CHAPTER, GRADO_RENAIS_FULL);
    GradoState_WriteSymbol(GRADO_FLAG_CH07_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH07_GUARD_KEPT, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH08_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_STATE_NO_CHAPTER, GRADO_SALTROAD_CONCEDE);
    GradoState_WriteSymbol(GRADO_FLAG_CH09_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_STATE_NO_CHAPTER, GRADO_MEDNET_STRONG);
    GradoState_WriteSymbol(GRADO_FLAG_CH10_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_STATE_NO_CHAPTER, GRADO_TRUTH_FULL);
    GradoState_WriteSymbol(GRADO_FLAG_CH11_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_STATE_NO_CHAPTER, GRADO_RATION_FRONTIER);
    GradoState_WriteSymbol(GRADO_FLAG_CH12_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
    if (ch == GRADO_CHAPTER_CH15)
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH13_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_STATE_NO_CHAPTER, GRADO_WYVERN_SHIELD);
        GradoState_WriteSymbol(GRADO_FLAG_CH14_CLEAR, GRADO_STATE_NO_CHAPTER, 1);
        GradoState_WriteSymbol(GRADO_STATE_VILLAGE, GRADO_STATE_NO_CHAPTER, GRADO_VILLAGE_SELF);
    }

    LoadUnits(kPartyCh13);
    WriteGameSave(SAVE_ID_GAME0);
    EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);

    /* Pack into exact ARM32 GBA SRAM layout (SuspendSaveBlock is 8056 bytes on ARM32 vs 8072 on x86-64;
     * GlobalSaveInfo=100, SaveBlockInfo=16, GameSaveBlock=3528, ExpansionSaveMeta=92 are byte-identical). */
    {
        u8 gbaSram[CART_SRAM_SIZE];
        struct SaveBlockInfo blk;

        memset(gbaSram, 0xFF, sizeof(gbaSram));
        memcpy(gbaSram + 0x0000, &gSram->globalSaveInfo, sizeof(struct GlobalSaveInfo));
        memcpy(gbaSram + 0x3FC4, &gSram->gameSaveBlocks[0], sizeof(struct GameSaveBlock));
        blk = gSram->saveBlockInfo[SAVE_ID_GAME0];
        blk.offset = 0x3FC4u;
        blk.size = (u16)sizeof(struct GameSaveBlock);
        blk.checksum32 = ComputeChecksum32((const u32 *)(gbaSram + 0x3FC4), (int)blk.size);
        memcpy(gbaSram + 0x0064, &blk, sizeof(blk));
        memcpy(gbaSram + 0x73A4, &gSram->expansionSaveMeta, sizeof(struct ExpansionSaveMeta));

        fp = fopen(outPath, "wb");
        EXPECT(fp != NULL);
        EXPECT(fwrite(gbaSram, 1, sizeof(gbaSram), fp) == sizeof(gbaSram));
        fclose(fp);
    }
}

int main(int argc, char ** argv)
{
    if (argc == 4 && strcmp(argv[1], "--emit-sram") == 0)
    {
        EmitNativeGameSaveSram(argv[2], argv[3]);
        return 0;
    }

    RunTestCh13Wyverns();
    RunTestCh14Village();
    RunTestCh15DualChoice();
    RunTestCh16SouthernFissure();
    RunTestChapterTitles();
    printf("{\"status\":\"ok\",\"tests\":[\"TEST-CH13-MAIN\",\"TEST-CH14-MAIN\",\"TEST-CH15-MAIN\",\"TEST-CH16-MAIN\",\"TEST-CHOICE-DUAL\",\"TEST-CH-TITLES-0..17\"]}\n");
    return 0;
}
