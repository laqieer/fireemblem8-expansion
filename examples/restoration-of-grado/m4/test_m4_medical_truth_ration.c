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
#include "EAstdlib.h"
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
static u8 sTestBmMapUnitRows[32][32];
static u8 * sTestBmMapUnitPtrs[32];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
struct Vec2 gBmMapSize = { 26, 17 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 9001;
static u32 sTestEventSlotCounter = 0u;
static const u16 * sLastCalledEvent = NULL;
static int sCallEventCount = 0;
static const u16 * sLastBattleEvent = NULL;
static int sBattleQuoteCount = 0;
static u16 sLastBattleQuoteMsg = 0;
static char sLastTitleStr[64];
static int sBonusLevelCalls = 0;
static int sVendorOpenCount = 0;
static const u16 * sLastVendorList = NULL;
static int sTileChangeCount = 0;
static int sLastTileChangeId = -1;
static int sStopAtCommonPrep = 0;

/* Production EventScr bytecode & menu execution trace state */
enum TestMenuActionKind {
    MENU_INPUT_SELECT = 1,
    MENU_INPUT_B      = 2,
};

struct TestMenuInput {
    int kind;
    int idx;
};

static u16 sEvStateBits = 0;
static int sFaduCount = 0;
static int sGameOverCalled = 0;
static int sNextChapter = -1;
static u16 sTextShowMsgs[64];
static u16 sTextShowEvBits[64];
static int sTextShowCount = 0;
static u16 sEvBitModifyTrace[32];
static int sEvBitModifyCount = 0;
static struct TestMenuInput sMenuQueue[32];
static int sMenuQueueHead = 0;
static int sMenuQueueTail = 0;
static int sMenuOpenCount = 0;
static int sMenuBlockedBCount = 0;
static int sRequireNoSkipInMenus = 0;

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
extern u8 VisitCommandUsability(const struct MenuItemDef * def, int number);
extern u8 VendorCommandUsability(const struct MenuItemDef * def, int number);
extern void StartVendorScreenOrphaned(struct Unit * u, const u16 * l);

static void ResetScriptTrace(u16 initialEvBits)
{
    sEvStateBits = initialEvBits;
    sFaduCount = 0;
    sGameOverCalled = 0;
    sNextChapter = -1;
    sTextShowCount = 0;
    sEvBitModifyCount = 0;
    sMenuQueueHead = 0;
    sMenuQueueTail = 0;
    sMenuOpenCount = 0;
    sMenuBlockedBCount = 0;
    sRequireNoSkipInMenus = 0;
    sVendorOpenCount = 0;
    sLastVendorList = NULL;
}

static void PushMenuSelect(int idx)
{
    EXPECT(sMenuQueueTail < 32);
    sMenuQueue[sMenuQueueTail].kind = MENU_INPUT_SELECT;
    sMenuQueue[sMenuQueueTail].idx = idx;
    sMenuQueueTail++;
}

static void PushMenuPressB(void)
{
    EXPECT(sMenuQueueTail < 32);
    sMenuQueue[sMenuQueueTail].kind = MENU_INPUT_B;
    sMenuQueue[sMenuQueueTail].idx = -1;
    sMenuQueueTail++;
}

static int FindTextShowIndex(u16 msgId, u16 * evBitsOut)
{
    int i;
    for (i = 0; i < sTextShowCount; i++)
    {
        if (sTextShowMsgs[i] == msgId)
        {
            if (evBitsOut != NULL)
                *evBitsOut = sTextShowEvBits[i];
            return i;
        }
    }
    return -1;
}

static int TestUnitHasItem(const struct Unit * u, int itemId)
{
    int i;
    if (u == NULL)
        return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if ((u->items[i] & 0xFF) == itemId)
            return TRUE;
    return FALSE;
}

static int FindEventLabelPc(const EventScr * scr, u16 targetLabel)
{
    int pc = 0;
    int guard = 0;
    while (guard < 1024)
    {
        EventScr word = scr[pc];
        u8 cmd = (u8)((word >> 8) & 0xFFu);
        u8 lenHalf = (u8)((word >> 4) & 0xFu);
        u16 arg0 = (u16)((word >> 16) & 0xFFFFu);
        int stride = (lenHalf >= 2) ? (lenHalf / 2) : 1;

        guard++;
        if (cmd == EV_CMD_LABEL && arg0 == targetLabel)
            return pc;
        if (cmd == EV_CMD_END)
            break;
        pc += stride;
    }
    return -1;
}

/* Deterministic bytecode interpreter for compiled production EventScr scripts on 64-bit host. */
static void RunEventScript(const EventScr * scr)
{
    int pc = 0;
    int steps = 0;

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
        gEventSlots[EVT_SLOT_0] = 0;

        if (cmd == EV_CMD_END)
            return;

        if (cmd == EV_CMD_EVBITMODIFY)
        {
            EXPECT(sEvBitModifyCount < 32);
            sEvBitModifyTrace[sEvBitModifyCount++] = arg0;
            if ((sEvStateBits & EV_STATE_SKIPPING) != 0 && arg0 != 0)
                sEvStateBits = (u16)((sEvStateBits & ~EV_STATE_SKIPPING) | EV_STATE_FADEDIN);
            switch (arg0)
            {
                case 0:
                    sEvStateBits &= (u16)~EV_STATE_NOSKIP;
                    sEvStateBits &= (u16)~EV_STATE_0020;
                    sEvStateBits &= (u16)~EV_STATE_0040;
                    break;
                case 1:
                    sEvStateBits |= EV_STATE_NOSKIP;
                    sEvStateBits |= EV_STATE_0020;
                    sEvStateBits |= EV_STATE_0040;
                    break;
                case 2:
                    sEvStateBits &= (u16)~EV_STATE_NOSKIP;
                    sEvStateBits &= (u16)~EV_STATE_0020;
                    sEvStateBits |= EV_STATE_0040;
                    break;
                case 3:
                    sEvStateBits |= EV_STATE_NOSKIP;
                    sEvStateBits &= (u16)~EV_STATE_0020;
                    sEvStateBits &= (u16)~EV_STATE_0040;
                    break;
                case 4:
                    sEvStateBits |= EV_STATE_NOSKIP;
                    sEvStateBits |= EV_STATE_0020;
                    sEvStateBits &= (u16)~EV_STATE_0040;
                    break;
                default:
                    FailTest("unsupported EVBIT_MODIFY mode", __LINE__);
                    break;
            }
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_EVSET)
        {
            if (sub == EVSUBCMD_EVBIT_F)
                sEvStateBits &= (u16)~(1u << arg0);
            else if (sub == EVSUBCMD_EVBIT_T)
                sEvStateBits |= (u16)(1u << arg0);
            else if (sub == EVSUBCMD_ENUF)
                ClearFlag(arg0);
            else if (sub == EVSUBCMD_ENUT)
                SetFlag(arg0);
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_EVCHECK)
        {
            if (sub == EVSUBCMD_CHECK_EVBIT)
                gEventSlots[EVT_SLOT_C] = ((sEvStateBits >> arg0) & 1u) ? 1u : 0u;
            else if (sub == EVSUBCMD_CHECK_EVENTID)
                gEventSlots[EVT_SLOT_C] = CheckFlag(arg0) ? 1u : 0u;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_FADE)
        {
            if ((sEvStateBits & EV_STATE_SKIPPING) == 0)
            {
                if (sub == EVSUBCMD_FADU)
                {
                    sEvStateBits &= (u16)~EV_STATE_FADEDIN;
                    sFaduCount++;
                }
                else if (sub == EVSUBCMD_FADI)
                {
                    sEvStateBits |= EV_STATE_FADEDIN;
                }
            }
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_ASMC)
        {
            void (*fn)(ProcPtr) = (void (*)(ProcPtr))(uintptr_t)scr[pc + 1];
            EXPECT(fn != NULL);
            if (!(sub == 1 && (sEvStateBits & EV_STATE_SKIPPING) != 0))
                fn(NULL);
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_SVAL)
        {
            EXPECT(arg0 < EVENT_SLOT_COUNT);
            gEventSlots[arg0] = (u32)scr[pc + 1];
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_LABEL)
        {
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GOTO)
        {
            int dst = FindEventLabelPc(scr, arg0);
            EXPECT(dst >= 0);
            pc = dst + 1;
            continue;
        }

        if (cmd == EV_CMD_BRANCH)
        {
            u16 s1 = (u16)(scr[pc + 1] & 0xFFFFu);
            u16 s2 = (u16)((scr[pc + 1] >> 16) & 0xFFFFu);
            int v1, v2, take = 0;
            EXPECT(s1 < EVENT_SLOT_COUNT && s2 < EVENT_SLOT_COUNT);
            v1 = (int)gEventSlots[s1];
            v2 = (int)gEventSlots[s2];
            if (sub == EVSUBCMD_BEQ) take = (v1 == v2);
            else if (sub == EVSUBCMD_BNE) take = (v1 != v2);
            else if (sub == EVSUBCMD_BGE) take = (v1 >= v2);
            else if (sub == EVSUBCMD_BGT) take = (v1 > v2);
            else if (sub == EVSUBCMD_BLE) take = (v1 <= v2);
            else if (sub == EVSUBCMD_BLT) take = (v1 < v2);
            if (take)
            {
                int dst = FindEventLabelPc(scr, arg0);
                EXPECT(dst >= 0);
                pc = dst + 1;
            }
            else
            {
                pc += stride;
            }
            continue;
        }

        if (cmd == EV_CMD_CALL)
        {
            const EventScr * callee = (const EventScr *)(uintptr_t)scr[pc + 1];
            EXPECT(callee != NULL);
            if (callee == EventScr_GameOver)
                sGameOverCalled++;
            else if (callee == EventScr_CommonPrep)
            {
                if (sStopAtCommonPrep)
                    return;
            }
            else
                RunEventScript(callee);
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if ((sEvStateBits & EV_STATE_SKIPPING) == 0)
            {
                EXPECT(sTextShowCount < 64);
                sTextShowMsgs[sTextShowCount] = arg0;
                sTextShowEvBits[sTextShowCount] = sEvStateBits;
                sTextShowCount++;
            }
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTO)
        {
            s16 pid = (s16)arg0;
            struct Unit * tgt = (pid == CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(pid);
            EXPECT(tgt != NULL);
            EXPECT(UnitAddItem(tgt, MakeNewItem((int)gEventSlots[EVT_SLOT_3])));
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTOMAIN)
        {
            s16 pid = (s16)arg0;
            struct Unit * tgt = (pid == CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(pid);
            EXPECT(tgt != NULL && UNIT_FACTION(tgt) == FACTION_BLUE);
            gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
        {
            sNextChapter = (int)arg0;
            pc += stride;
            continue;
        }

        pc += stride;
    }
    FailTest("EventScr step limit exceeded", __LINE__);
}

/* 64-bit-safe production EventListScr evaluator mirroring src/eventinfo.c */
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
        if (flag == 0 || !CheckFlag(flag))
        {
            if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_SHOP)
            {
                s8 ex = (s8)(scr[2] & 0xFFu);
                s8 ey = (s8)((scr[2] >> 8) & 0xFFu);
                u8 tcmd = (u8)((scr[2] >> 16) & 0xFFu);
                if (ex == x && ey == y)
                    return tcmd;
            }
        }
        scr += 3;
    }
    return TILE_COMMAND_NONE;
}

static int HostRunLocationTileEvent(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (grp == NULL || grp->locationBasedEvents == NULL)
        return FALSE;

    scr = grp->locationBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (flag == 0 || !CheckFlag(flag))
        {
            if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_SHOP)
            {
                s8 ex = (s8)(scr[2] & 0xFFu);
                s8 ey = (s8)((scr[2] >> 8) & 0xFFu);
                u8 tcmd = (u8)((scr[2] >> 16) & 0xFFu);
                if (ex == x && ey == y)
                {
                    if (cmd == EVT_LIST_CMD_SHOP && tcmd == TILE_COMMAND_VENDOR)
                    {
                        StartVendorScreenOrphaned(gActiveUnit, (const u16 *)(uintptr_t)scr[1]);
                        return TRUE;
                    }
                    SetFlag(flag);
                    if (scr[1] != (EventListScr)EVENT_NOSCRIPT && scr[1] != 0)
                        RunEventScript((const EventScr *)(uintptr_t)scr[1]);
                    return TRUE;
                }
            }
        }
        scr += 3;
    }
    return FALSE;
}

static int HostMatchMiscEntry(const EventListScr * scr)
{
    u16 cmd = (u16)(scr[0] & 0xFFFFu);
    u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
    if (flag != 0 && CheckFlag(flag))
        return FALSE;

    if (cmd == EVT_LIST_CMD_FLAG)
    {
        u32 trig = (u32)scr[2];
        return (trig == 0 || trig == 100 || CheckFlag((int)trig)) ? TRUE : FALSE;
    }
    if (cmd == EVT_LIST_CMD_AREA)
    {
        s8 x, y, x1, y1, x2, y2;
        if (gActiveUnit == NULL)
            return FALSE;
        x = gActiveUnit->xPos;
        y = gActiveUnit->yPos;
        x1 = (s8)(scr[2] & 0xFFu);
        y1 = (s8)((scr[2] >> 8) & 0xFFu);
        x2 = (s8)((scr[2] >> 16) & 0xFFu);
        y2 = (s8)((scr[2] >> 24) & 0xFFu);
        if (((x1 <= x && x <= x2) || (x2 <= x && x <= x1))
            && ((y1 <= y && y <= y2) || (y2 <= y && y <= y1)))
            return TRUE;
        return FALSE;
    }
    if (cmd == EVT_LIST_CMD_E)
    {
        s8 (*cond)(struct EventInfo *) = (s8 (*)(struct EventInfo *))(uintptr_t)scr[2];
        EXPECT(cond != NULL);
        return cond(NULL) ? TRUE : FALSE;
    }
    return FALSE;
}

static int HostCheckForWaitEvents(void)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (CheckFlag(EVFLAG_GAMEOVER))
        return TRUE;
    if (grp == NULL || grp->miscBasedEvents == NULL)
        return FALSE;

    scr = grp->miscBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        if (HostMatchMiscEntry(scr))
            return TRUE;
        scr += 3;
    }
    return FALSE;
}

/* Mirrors PlayerPhase/CpPerform wait-event loop: fails loudly if any entry infinite-loops! */
static int HostRunWaitEventsBounded(int maxIterations)
{
    int iter = 0;

    while (HostCheckForWaitEvents())
    {
        const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
        const EventListScr * scr;

        EXPECT(iter < maxIterations);
        iter++;

        if (CheckFlag(EVFLAG_GAMEOVER))
        {
            sGameOverCalled++;
            break;
        }

        scr = grp->miscBasedEvents;
        while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
        {
            if (HostMatchMiscEntry(scr))
            {
                u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
                const EventScr * ev = (const EventScr *)(uintptr_t)scr[1];
                SetFlag(flag);
                if (ev == EventScr_GameOver)
                    sGameOverCalled++;
                else if (ev != NULL && (uintptr_t)ev != EVENT_NOSCRIPT)
                    RunEventScript(ev);
                if (sGameOverCalled > 0)
                    return iter;
            }
            scr += 3;
        }
    }
    return iter;
}

/* Mirrors RunPhaseSwitchEvents() turnBasedEvents execution. */
static int HostRunTurnEvents(void)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;
    int executed = 0;

    if (grp == NULL || grp->turnBasedEvents == NULL)
        return 0;

    scr = grp->turnBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_TURN && (flag == 0 || !CheckFlag(flag)))
        {
            int turn = (int)(scr[2] & 0xFFu);
            int maxTurn = (int)((scr[2] >> 8) & 0xFFu);
            int faction = (int)((scr[2] >> 16) & 0xFFFFu);
            if (maxTurn == 0)
                maxTurn = turn;
            else if (maxTurn == 0xFF)
                maxTurn = 0x7FFFFFFF;
            if (turn <= gPlaySt.chapterTurnNumber && gPlaySt.chapterTurnNumber <= maxTurn
                && gPlaySt.faction == faction)
            {
                const EventScr * ev = (const EventScr *)(uintptr_t)scr[1];
                SetFlag(flag);
                if (ev != NULL && (uintptr_t)ev != EVENT_NOSCRIPT)
                    RunEventScript(ev);
                executed++;
            }
        }
        scr += 3;
    }
    return executed;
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
    sBattleQuoteCount = 0;
    sLastBattleQuoteMsg = 0;
    sBonusLevelCalls = 0;
    sTileChangeCount = 0;
    sLastTileChangeId = -1;
    sStopAtCommonPrep = 0;

    for (y = 0; y < 32; y++)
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
    sTestClassData[CLASS_RECRUIT].baseCon = 6;
    sTestClassData[CLASS_CIVILIAN_M1].baseCon = 4;
    sTestClassData[CLASS_CIVILIAN_M2].baseCon = 6;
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
    u->xPos = d->xPosition;
    u->yPos = d->yPosition;
    u->ai1 = d->ai[0];
    u->ai2 = d->ai[1];
    u->ai_config = (u16)(d->ai[2] | (d->ai[3] << 8));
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
struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p)
{
    (void)p;
    EXPECT(d != NULL);
    sMenuOpenCount++;
    if (sRequireNoSkipInMenus)
    {
        EXPECT((sEvStateBits & EV_STATE_NOSKIP) != 0);
        EXPECT((sEvStateBits & EV_STATE_SKIPPING) == 0);
        EXPECT((sEvStateBits & EV_STATE_FADEDIN) == 0);
        EXPECT(sFaduCount >= 1);
    }
    while (1)
    {
        struct TestMenuInput inp;
        EXPECT(sMenuQueueHead < sMenuQueueTail);
        inp = sMenuQueue[sMenuQueueHead++];
        if (inp.kind == MENU_INPUT_B)
        {
            u8 act;
            EXPECT(d->onBPress != NULL);
            act = d->onBPress(NULL, NULL);
            if ((act & MENU_ACT_END) != 0)
                return NULL;
            sMenuBlockedBCount++;
        }
        else if (inp.kind == MENU_INPUT_SELECT)
        {
            int count = 0;
            u8 act;
            while (d->menuItems[count].isAvailable != NULL)
                count++;
            EXPECT(inp.idx >= 0 && inp.idx < count);
            EXPECT(d->menuItems[inp.idx].isAvailable(&d->menuItems[inp.idx], inp.idx) == MENU_ENABLED);
            EXPECT(d->menuItems[inp.idx].onSelected != NULL);
            act = d->menuItems[inp.idx].onSelected(NULL, NULL);
            if ((act & MENU_ACT_END) != 0)
                return NULL;
        }
    }
}
void StartArmoryScreen(struct Unit * u, const u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void CallEvent(const u16 * ev, u8 t) { (void)t; sCallEventCount++; sLastCalledEvent = ev; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { sBattleQuoteCount++; sLastBattleQuoteMsg = m; }
void CallBattleQuoteEventInBattle(u16 m) { sBattleQuoteCount++; sLastBattleQuoteMsg = m; }
void EventEngine_CreateBattle(const u16 * ev) { sLastBattleEvent = ev; }
u32 GetBattleMapKind(void) { return 0; }
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y) { (void)e; (void)a; (void)b; (void)y; }
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
int GetUnitItemSlot(struct Unit * u, int i) { (void)u; (void)i; return -1; }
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
int GetItemIndex(int item) { return item & 0xFF; }
int GetMapChangeIdAt(int x, int y)
{
    int result = -1;
    const struct MapChange * mc = GetChapterMapChangesPointer(gPlaySt.chapterIndex);

    if (mc == NULL)
        return result;

    while (mc->id >= 0)
    {
        if (x >= mc->xOrigin
            && y >= mc->yOrigin
            && mc->xOrigin + mc->xSize - 1 >= x
            && mc->yOrigin + mc->ySize - 1 >= y)
            result = mc->id;
        ++mc;
    }
    return result;
}
void CallTileChangeEvent(u16 id) { sTileChangeCount++; sLastTileChangeId = (int)id; }
int NextRN_100(void) { return 50; }
int GetUnitLuck(struct Unit * unit) { return unit != NULL ? (int)unit->lck : 0; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void StartArmoryScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; sVendorOpenCount++; sLastVendorList = l; }
void StartSecretShopScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
CONST_DATA EventScr EventScr_GameOver[] = { 0 };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };

const struct CharacterData * GetCharacterData(int id) { return (id > 0 && id < 0x100) ? &sTestCharData[id] : NULL; }
const struct ClassData * GetClassData(int id) { return (id >= 0 && id < 0x100) ? &sTestClassData[id] : &sTestClassData[0]; }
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

/* TEST-CH09-MAIN: Elna/Artur join, Relief Station +500G & conditional Vendor unlock,
 * non-infinite AREA depot loop across Red & Blue turns, Suspend reload, and 4-condition MEDNET. */
static void RunTestCh09MedicalNetwork(void)
{
    u16 val = 0;
    u32 goldBefore;
    struct Unit * amelia;
    struct Unit * agit;
    struct Unit * depotFighter = NULL;
    struct Unit * doc;
    int i;

    /* 1. STRONG: Natasha active, both doctors alive, depot retaken, agitator defeated! */
    ResetTestWorld(GRADO_CHAPTER_CH09, PLAY_FLAG_HARD, 1);
    ResetTestSram();
    ResetScriptTrace(0);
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

    /* Village (2,3) real location event bytecode (+1000G once) and village map changes */
    {
        const struct MapChange * mc = GetChapterMapChangesPointer(GRADO_CHAPTER_CH09);
        const u16 * ruins;
        const u16 * closed;
        EXPECT(mc != NULL);
        ruins = (const u16 *)mc[0].data;
        closed = (const u16 *)mc[1].data;
        EXPECT(mc[0].id == 0 && mc[0].xOrigin == 1 && mc[0].yOrigin == 2 && mc[0].xSize == 3 && mc[0].ySize == 2
            && ruins != NULL && ruins[0] == 0x0B90 && ruins[4] == 0x0C14);
        EXPECT(mc[1].id == 1 && mc[1].xOrigin == 2 && mc[1].yOrigin == 3 && mc[1].xSize == 1 && mc[1].ySize == 1
            && closed != NULL && closed[0] == 0x0080);
        EXPECT(mc[2].id == -1);
    }
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    gActiveUnit = amelia;
    goldBefore = gPlaySt.partyGoldAmount;
    EXPECT(HostRunLocationTileEvent(2, 3) == TRUE);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_VILLAGE, NULL) >= 0);
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);
    EXPECT(HostRunLocationTileEvent(2, 3) == FALSE); /* one-shot via EVFLAG_TMP(23) */
    GradoCh09_VisitVillage();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1000);

    /* Finding 4935730928: Relief Station (13,3) starts as Visit (+500G) and Vendor is CLOSED! */
    sTestBmMapTerrainRows[3][19] = 0x07; /* TERRAIN_VENDOR (matches CH09.mar) */
    amelia->xPos = 19;
    amelia->yPos = 3;
    amelia->state &= ~US_HAS_MOVED;
    EXPECT(GradoCh09_IsShopOpen() == FALSE);
    EXPECT(GetAvailableTileEventCommand(19, 3) == TILE_COMMAND_VISIT);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED);

    /* Execute real Relief Station House bytecode -> awards +500G once, sets SHOP_OPEN=1, unlocks Vendor! */
    ResetScriptTrace(0);
    goldBefore = gPlaySt.partyGoldAmount;
    EXPECT(HostRunLocationTileEvent(19, 3) == TRUE);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_RELIEF, NULL) >= 0);
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
    EXPECT(GradoCh09_IsShopOpen() == TRUE);
    EXPECT(GetAvailableTileEventCommand(19, 3) == TILE_COMMAND_VENDOR);
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    GradoCh09_VisitReliefStation(); /* one-shot guard */
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
    /* Second interaction at (19,3) now opens the CH-09 Vendor! */
    EXPECT(HostRunLocationTileEvent(19, 3) == TRUE);
    EXPECT(sVendorOpenCount == 1 && sLastVendorList != NULL && sLastVendorList[0] == ITEM_STAFF_HEAL);

    /* Finding 4935730602: CH-09 depot AREA(EVFLAG_TMP(22), ..., 8,2,8,2) must NEVER infinite-loop!
     * (a) Enemy Red Fighter waiting on (8,2) breaks loop in 1 iteration without consuming player's depot. */
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->xPos == 11 && u->yPos == 2)
        {
            depotFighter = u;
            break;
        }
    }
    EXPECT(depotFighter != NULL);
    ResetScriptTrace(0);
    gPlaySt.chapterTurnNumber = 1;
    gPlaySt.faction = FACTION_RED;
    gActiveUnit = depotFighter;
    EXPECT(HostRunWaitEventsBounded(8) == 1);
    EXPECT(CheckFlag(EVFLAG_TMP(22)));
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &val) != GRADO_STATE_VALUE_VALID || val == 0);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_DEPOT, NULL) < 0);
    EXPECT(!TestUnitHasItem(depotFighter, ITEM_STAFF_RESTORE));

    /* (b) Turn 2 Blue phase runs TURN(0, ResetDepotFlagIfUnretaken, 1, 255, FACTION_BLUE) -> re-arms AREA! */
    ResetScriptTrace(0);
    gPlaySt.chapterTurnNumber = 2;
    gPlaySt.faction = FACTION_BLUE;
    EXPECT(HostRunTurnEvents() == 1);
    EXPECT(!CheckFlag(EVFLAG_TMP(22)));

    /* (b2) Negative controls for expanded (7,1)-(11,2) plaza: slain blue unit (US_DEAD),
     * living Phantom (CLASS_PHANTOM), and slain Phantom (pCharacterData == NULL) MUST NOT
     * trigger EventScr_GradoCh09_RetakeDepot, lose ITEM_STAFF_RESTORE, or burn EVFLAG_TMP(22). */
    {
        struct Unit deadBlue;
        struct Unit phantom;
        struct ClassData phantomCls;
        const EventListScr * depotEntry = NULL;
        const EventListScr * scr = gGradoCh09Events.miscBasedEvents;
        while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
        {
            if (((scr[0] >> 16) & 0xFFFFu) == EVFLAG_TMP(22))
            {
                depotEntry = scr;
                break;
            }
            scr += 3;
        }
        EXPECT(depotEntry != NULL);

        memset(&deadBlue, 0, sizeof(deadBlue));
        deadBlue.index = FACTION_BLUE + 5;
        deadBlue.pCharacterData = amelia->pCharacterData;
        deadBlue.pClassData = amelia->pClassData;
        deadBlue.xPos = 10;
        deadBlue.yPos = 2;
        deadBlue.state = US_DEAD | US_HIDDEN;
        gActiveUnit = &deadBlue;
        SetFlag(EVFLAG_TMP(22));
        ResetScriptTrace(0);
        RunEventScript((const EventScr *)(uintptr_t)depotEntry[1]);
        EXPECT(!CheckFlag(EVFLAG_TMP(22)));
        EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_DEPOT, NULL) < 0);
        EXPECT(!TestUnitHasItem(&deadBlue, ITEM_STAFF_RESTORE));

        memset(&phantom, 0, sizeof(phantom));
        memset(&phantomCls, 0, sizeof(phantomCls));
        phantomCls.number = CLASS_PHANTOM;
        phantom.index = FACTION_BLUE + 6;
        phantom.pCharacterData = amelia->pCharacterData;
        phantom.pClassData = &phantomCls;
        phantom.xPos = 17;
        phantom.yPos = 2;
        gActiveUnit = &phantom;
        SetFlag(EVFLAG_TMP(22));
        ResetScriptTrace(0);
        RunEventScript((const EventScr *)(uintptr_t)depotEntry[1]);
        EXPECT(!CheckFlag(EVFLAG_TMP(22)));
        EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_DEPOT, NULL) < 0);
        EXPECT(!TestUnitHasItem(&phantom, ITEM_STAFF_RESTORE));

        phantom.pCharacterData = NULL;
        phantom.state = US_DEAD;
        SetFlag(EVFLAG_TMP(22));
        ResetScriptTrace(0);
        RunEventScript((const EventScr *)(uintptr_t)depotEntry[1]);
        EXPECT(!CheckFlag(EVFLAG_TMP(22)));
        EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_DEPOT, NULL) < 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &val) != GRADO_STATE_VALUE_VALID || val == 0);
    }

    /* (c) Blue Amelia moves onto (8,2) -> wait-event loop terminates in 1 iteration, retakes depot & gives Restore! */
    depotFighter->state |= US_DEAD;
    amelia->xPos = 11;
    amelia->yPos = 2;
    gActiveUnit = amelia;
    ResetScriptTrace(0);
    EXPECT(HostRunWaitEventsBounded(8) == 1);
    EXPECT(CheckFlag(EVFLAG_TMP(22)));
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_DEPOT, NULL) >= 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_PACIFY, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(TestUnitHasItem(amelia, ITEM_STAFF_RESTORE));
    /* Repeated wait-event check on (8,2) does NOT re-trigger! */
    EXPECT(HostCheckForWaitEvents() == FALSE);

    /* (d) Turn 3 Blue phase: depot already retaken so EVFLAG_TMP(22) STAYS set, and Turn3Omen fires! */
    ResetScriptTrace(0);
    gPlaySt.chapterTurnNumber = 3;
    gPlaySt.faction = FACTION_BLUE;
    EXPECT(HostRunTurnEvents() == 2);
    EXPECT(CheckFlag(EVFLAG_TMP(22)));
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_OMEN, NULL) >= 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_OMEN, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Mid-chapter Suspend Save/Load restoration (Finding 4935730839) */
    {
        struct GradoStateLoadDiagnostic diag;
        u32 savedGold = gPlaySt.partyGoldAmount;
        gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
        WriteGameSave(SAVE_ID_GAME0);
        WriteSuspendSave(SAVE_ID_SUSPEND);
        memset(&gPlaySt, 0, sizeof(gPlaySt));
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(gPlaySt.chapterIndex == GRADO_CHAPTER_CH09);
        EXPECT(gPlaySt.partyGoldAmount == savedGold);
        EXPECT(CheckFlag(EVFLAG_TMP(22)) && CheckFlag(EVFLAG_TMP(24)));
        EXPECT(GradoCh09_IsShopOpen() == TRUE);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        gActiveUnit->xPos = 19;
        gActiveUnit->yPos = 3;
        gActiveUnit->state &= ~US_HAS_MOVED;
        EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    }

    /* Defeat agitator & run real EventScr_GradoCh09_Ending bytecode -> STRONG + MNC2(CH10) */
    agit = GetUnitFromCharId(GRADO_CHAR_BOSS_CH09_AGITATOR);
    EXPECT(agit != NULL);
    agit->state |= US_DEAD;
    ResetScriptTrace(0);
    RunEventScript(gGradoCh09Events.endingSceneEvents);
    EXPECT(gEventSlots[EVT_SLOT_C] == GRADO_MEDNET_STRONG);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DOCTORS_SAFE, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH09_END_01, NULL) >= 0);
    EXPECT(sNextChapter == GRADO_CHAPTER_CH10);

    /* Persist GRADO_FLAG_CH09_MEDNET == STRONG across real Normal SRAM save/reload! */
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_MEDNET_STRONG);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_ELNA, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_ARTUR, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* 2. BASE (Finding 4942735832): depot retaken + 1 of 2 doctors dies -> BASE and DOCTORS_SAFE cleared to 0! */
    ResetTestWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    GradoCh09_RetakeDepot();
    /* First compute with both doctors alive so DOCTORS_SAFE starts at 1, then verify partial loss clears it. */
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_BASE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DOCTORS_SAFE, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    doc = GetUnitFromCharId(GRADO_CHAR_CH09_DOCTOR);
    EXPECT(doc != NULL);
    doc->state |= US_DEAD;
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_BASE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DOCTORS_SAFE, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* 3. WEAK (a): depot NOT retaken -> WEAK; killing all doctors also keeps DOCTORS_SAFE cleared */
    ResetTestWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_WEAK);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DOCTORS_SAFE, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH09_DOCTOR)
            u->state |= US_DEAD;
    }
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_WEAK);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DOCTORS_SAFE, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* 4. WEAK (b): Natasha retired via native CheckBattleDefeatTalk + DisplayDefeatTalkForPid
     * even with depot+doctors+agitator -> WEAK without Game Over! */
    ResetTestWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    GradoCh09_RetakeDepot();
    GetUnitFromCharId(GRADO_CHAR_BOSS_CH09_AGITATOR)->state |= US_DEAD;
    EXPECT(GetUnitFromCharId(GRADO_CHAR_NATASHA) != NULL);
    EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_NATASHA) == 1);
    DisplayDefeatTalkForPid(GRADO_CHAR_NATASHA);
    EXPECT(sBattleQuoteCount == 1 && sLastBattleQuoteMsg == GRADO_MSG_SCN_CH04_RETREAT_NATASHA);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoCh09_ComputeMedicalNetwork() == GRADO_MEDNET_WEAK);
    ResetScriptTrace(0);
    RunEventScript(gGradoCh09Events.endingSceneEvents);
    EXPECT(gEventSlots[EVT_SLOT_C] == GRADO_MEDNET_WEAK);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_MEDNET_WEAK);
}

/* TEST-CH10-MAIN: real EventScr_GradoCh10_Ending bytecode for all 3 CHOICE-TRUTH branches,
 * EVBIT_MODIFY(0x1) lock across choice+TRUTH_*_CONFIRM+cancel/confirm loop, idempotent +500G
 * clear payment, explicit witness-loss SEALED flow (no misleading menu), non-lethal Weiss, chests. */
static void RunTestCh10PublicTruth(void)
{
    static const struct { u16 choice; int menuIdx; u16 confirmMsg; u16 outcomeMsg; } kTruth[3] = {
        { GRADO_TRUTH_FULL,    0, GRADO_MSG_CHOICE_CH10_TRUTH_FULL_CONFIRM,    GRADO_MSG_SCN_CH10_CHOICE_TRUTH_FULL    },
        { GRADO_TRUTH_LIMITED, 1, GRADO_MSG_CHOICE_CH10_TRUTH_LIMITED_CONFIRM, GRADO_MSG_SCN_CH10_CHOICE_TRUTH_LIMITED },
        { GRADO_TRUTH_SEALED,  2, GRADO_MSG_CHOICE_CH10_TRUTH_SEALED_CONFIRM,  GRADO_MSG_SCN_CH10_CHOICE_TRUTH_SEALED  },
    };
    int k;
    u16 val = 0;

    for (k = 0; k < 3; k++)
    {
        u32 goldBefore;
        u16 confirmEvBits = 0;
        struct Unit * amelia;

        ResetTestWorld(GRADO_CHAPTER_CH10, 0, 1);
        ResetTestSram();
        ResetScriptTrace(0);
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH10) == &gGradoCh10Events);
        GradoCh10_InitOpeningState();
        EXPECT(GradoCh10_CountAliveWitnesses() == 3);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        gActiveUnit = amelia;

        /* Finding 4936488981: Verify open-chest MapChange table & CallTileChangeEvent dispatch! */
        {
            const struct MapChange * mc = GetChapterMapChangesPointer(GRADO_CHAPTER_CH10);
            EXPECT(mc != NULL);
            EXPECT(mc[0].id == 0 && mc[0].xOrigin == 2  && mc[0].yOrigin == 1 && mc[0].xSize == 1 && mc[0].ySize == 1 && *(const u16 *)mc[0].data == 0x0004);
            EXPECT(mc[1].id == 1 && mc[1].xOrigin == 16 && mc[1].yOrigin == 1 && mc[1].xSize == 1 && mc[1].ySize == 1 && *(const u16 *)mc[1].data == 0x0004);
            EXPECT(mc[2].id == -1);
            EXPECT(GetMapChangeIdAt(2, 1) == 0);
            EXPECT(GetMapChangeIdAt(16, 1) == 1);
            EXPECT(GetMapChangeIdAt(10, 7) == -1);
        }

        /* Scripted chests via BOTH real StartAvailableChestTileEvent and StartAvailableTileEvent,
         * executing real chest EventScr bytecode to verify Guiding Ring item & +1500G! */
        goldBefore = gPlaySt.partyGoldAmount;
        StartAvailableChestTileEvent(2, 1);
        EXPECT(sTileChangeCount == 1 && sLastTileChangeId == 0);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh10_ChestRing);
        RunEventScript(EventScr_GradoCh10_ChestRing);
        EXPECT(TestUnitHasItem(amelia, ITEM_GUIDINGRING));
        EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH10_CHEST_RING, NULL) >= 0);

        StartAvailableChestTileEvent(16, 1);
        EXPECT(sTileChangeCount == 2 && sLastTileChangeId == 1);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh10_ChestGold);
        RunEventScript(EventScr_GradoCh10_ChestGold);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1500);
        EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH10_CHEST_GOLD, NULL) >= 0);
        StartAvailableTileEvent(2, 1);
        EXPECT(sCallEventCount == 2); /* one-shot across both entrypoints! */
        EXPECT(sTileChangeCount == 2); /* no duplicate tile change on already-opened chest! */

        /* Non-lethal Weiss defeat override + post-combat AFEV cleanup bytecode */
        DisplayDefeatTalkForPid(GRADO_CHAR_WEISS);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh10_WeissWithdraw);
        RunEventScript(EventScr_GradoCh10_WeissWithdraw);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_WEISS) != NULL && GetUnitFromCharId(GRADO_CHAR_WEISS)->pClassData != NULL);
        EXPECT(HostRunWaitEventsBounded(8) == 1);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_WEISS) == NULL);

        /* Turn 4 Phantom named bytecode */
        gPlaySt.chapterTurnNumber = 4;
        gPlaySt.faction = FACTION_BLUE;
        EXPECT(HostRunTurnEvents() == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH10_PHANTOM_NAMED, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        /* Execute REAL EventScr_GradoCh10_Ending bytecode with EV_STATE_SKIPPING initially set!
         * Player presses B on 3-way menu (blocked), picks SEALED then cancels with No (loops back
         * under EVBIT_MODIFY(0x1)), then selects target branch and confirms Yes! */
        ResetScriptTrace(EV_STATE_SKIPPING);
        sRequireNoSkipInMenus = 1;
        PushMenuPressB();                 /* blocked on 3-way Truth menu */
        PushMenuSelect(2);                /* tentatively pick SEALED -> SEALED_CONFIRM */
        PushMenuSelect(1);                /* Confirm menu: No -> cancel & loop back to LABEL(0x10) */
        PushMenuSelect(kTruth[k].menuIdx);/* pick target branch -> target CONFIRM */
        PushMenuSelect(0);                /* Confirm menu: Yes -> commit! */

        goldBefore = gPlaySt.partyGoldAmount;
        RunEventScript(gGradoCh10Events.endingSceneEvents);

        EXPECT(sMenuQueueHead == sMenuQueueTail);
        EXPECT(sMenuBlockedBCount == 1);
        EXPECT(sMenuOpenCount == 4); /* 2x Truth menu + 2x Confirm menu */
        EXPECT(sFaduCount >= 1);     /* START skip triggered FADU(16) recovery */
        EXPECT(sEvBitModifyCount == 2 && sEvBitModifyTrace[0] == 0x1 && sEvBitModifyTrace[1] == 0x0);
        EXPECT((sEvStateBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == 0); /* restored AFTER commit */
        EXPECT(FindTextShowIndex(GRADO_MSG_CHOICE_CH10_TRUTH_SEALED_CONFIRM, &confirmEvBits) >= 0);
        EXPECT((confirmEvBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040));
        EXPECT(FindTextShowIndex(kTruth[k].confirmMsg, &confirmEvBits) >= 0);
        EXPECT((confirmEvBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040));
        EXPECT(FindTextShowIndex(kTruth[k].outcomeMsg, NULL) >= 0);
        EXPECT(sNextChapter == GRADO_CHAPTER_CH11);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == kTruth[k].choice);

        /* Finding 4935730987: CH-10 clear +500G gold payment is strictly idempotent! */
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
        GradoCh10_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);

        /* Persist STATE-TRUTH across real SRAM save/reload! */
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == kTruth[k].choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH10_WEISS_GONE, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH10_WITNESS_SAFE, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == 3);
        }
    }

    /* Finding 4935731043: All 3 witnesses dead -> EventScr_GradoCh10_Ending skips misleading
     * 3-way choice menu, explicitly shows SEALED message, commits GRADO_TRUTH_SEALED, no Game Over! */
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
    ResetScriptTrace(EV_STATE_SKIPPING); /* empty menu queue -> any menu open FAILS! */
    RunEventScript(gGradoCh10Events.endingSceneEvents);
    EXPECT(sMenuOpenCount == 0);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH10_CHOICE_TRUTH_PROMPT, NULL) < 0);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH10_CHOICE_TRUTH_SEALED, NULL) >= 0);
    EXPECT(sEvBitModifyCount == 2 && sEvBitModifyTrace[0] == 0x1 && sEvBitModifyTrace[1] == 0x0);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_TRUTH_SEALED);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH10_CLEAR, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(sNextChapter == GRADO_CHAPTER_CH11);
}

/* TEST-CH11-MAIN: MEDNET wagon HP (25/20/15), STATE-RENAIS==FULL (+1000G once),
 * grain delivery gate (blocked undelivered / cleared on depot zone OR carried by Amelia),
 * total convoy loss Game Over (post-action EVT_LIST_CMD_E), EVBIT_MODIFY(0x1) + RATION_*_CONFIRM, Suspend/Normal SRAM. */
static void RunTestCh11FamineRationing(void)
{
    static const struct { u16 mednet; int expectedHp; u16 renais; u32 expectedBonus; u16 ration; int menuIdx; u16 confirmMsg; u16 outcomeMsg; } kCases[3] = {
        { GRADO_MEDNET_STRONG, 25, GRADO_RENAIS_FULL,    1000u, GRADO_RATION_CAPITAL,  0, GRADO_MSG_CHOICE_CH11_RATION_CAPITAL_CONFIRM,  GRADO_MSG_SCN_CH11_CHOICE_RATION_CAPITAL  },
        { GRADO_MEDNET_BASE,   20, GRADO_RENAIS_LIMITED,    0u, GRADO_RATION_FRONTIER, 1, GRADO_MSG_CHOICE_CH11_RATION_FRONTIER_CONFIRM, GRADO_MSG_SCN_CH11_CHOICE_RATION_FRONTIER },
        { GRADO_MEDNET_WEAK,   15, GRADO_RENAIS_DECLINE,    0u, GRADO_RATION_EVEN,     2, GRADO_MSG_CHOICE_CH11_RATION_EVEN_CONFIRM,     GRADO_MSG_SCN_CH11_CHOICE_RATION_EVEN     },
    };
    int k;
    u16 val = 0;

    for (k = 0; k < 3; k++)
    {
        u32 goldBefore;
        u16 confirmEvBits = 0;
        struct Unit * amelia;
        struct Unit * wagon;
        struct Unit * krahl;
        struct Unit * raider;

        ResetTestWorld(GRADO_CHAPTER_CH11, 0, 1);
        ResetTestSram();
        ResetScriptTrace(0);
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH11) == &gGradoCh11Events);
        GradoState_WriteSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH11, kCases[k].mednet);
        GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH11, kCases[k].renais);

        /* Finding 4936488655: Prep save/reload regression test!
         * Run REAL EventScr_GradoCh11_Opening pre-Prep -> WriteGameSave -> reload (clears
         * temporary flags just like StartBattleMap) -> pre-Prep again -> complete post-Prep:
         * +1,000G Renais subsidy MUST be paid STRICTLY AFTER EventScr_CommonPrep and EXACTLY ONCE! */
        goldBefore = gPlaySt.partyGoldAmount;
        sStopAtCommonPrep = 1;
        RunEventScript(gGradoCh11Events.beginningSceneEvents);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore); /* NOT paid before Prep! */
        EXPECT(!CheckFlag(EVFLAG_TMP(18)));
        wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
        EXPECT(wagon != NULL && wagon->maxHP == kCases[k].expectedHp && wagon->curHP == kCases[k].expectedHp);

        /* Save from Prep and cold-reload via native normal save (clears gChapterFlagBits!) */
        gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
        WriteGameSave(SAVE_ID_GAME0);
        memset(&gPlaySt, 0, sizeof(gPlaySt));
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        }
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);
        EXPECT(!CheckFlag(EVFLAG_TMP(18)));

        /* Re-run pre-Prep opening after reload -> still 0 bonus paid! */
        ResetScriptTrace(0);
        sStopAtCommonPrep = 1;
        RunEventScript(gGradoCh11Events.beginningSceneEvents);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);
        EXPECT(!CheckFlag(EVFLAG_TMP(18)));

        /* Finish Prep and run full post-Prep opening -> awards +1,000G (when FULL) EXACTLY ONCE
         * with SCN-CH11-RENAIS-SUBSIDY dialogue strictly when FULL (never when LIMITED/DECLINE)! */
        ResetScriptTrace(0);
        sStopAtCommonPrep = 0;
        RunEventScript(gGradoCh11Events.beginningSceneEvents);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + kCases[k].expectedBonus);
        EXPECT(kCases[k].expectedBonus > 0 ? CheckFlag(EVFLAG_TMP(18)) : !CheckFlag(EVFLAG_TMP(18)));
        if (kCases[k].expectedBonus > 0)
            EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH11_RENAIS_SUBSIDY, NULL) >= 0);
        else
            EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH11_RENAIS_SUBSIDY, NULL) < 0);
        wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
        EXPECT(wagon != NULL && wagon->maxHP == kCases[k].expectedHp && wagon->curHP == kCases[k].expectedHp);
        EXPECT(wagon->ai1 == AI_A_06 && wagon->ai2 == GRADO_AI_B_ESCORT_DEST
            && wagon->ai_config == GRADO_AI_C_NO_RECOVERY);
        /* Repeated post-Prep call inside battle must NOT double-pay! */
        GradoCh11_InitOpeningState();
        GradoCh11_PayPostPrepSubsidy();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + kCases[k].expectedBonus);

        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);

        /* Case (a) (Finding 4935730732): Amelia at (18,6) with wagons still at (4,6)/(4,7) -> Seize MUST NOT clear! */
        amelia->xPos = 24;
        amelia->yPos = 8;
        gActiveUnit = amelia;
        ResetScriptTrace(0);
        EXPECT(GetAvailableTileEventCommand(24, 8) == TILE_COMMAND_SEIZE);
        EXPECT(HostRunLocationTileEvent(24, 8) == TRUE);
        EXPECT(!CheckFlag(EVFLAG_WIN));
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH11_OPEN_01_TALK, NULL) >= 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_DEPOT, GRADO_CHAPTER_CH11, &val) != GRADO_STATE_VALUE_VALID || val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_CLEAR, GRADO_CHAPTER_CH11, &val) != GRADO_STATE_VALUE_VALID || val == 0);
        EXPECT(GetAvailableTileEventCommand(24, 8) == TILE_COMMAND_SEIZE); /* still seizeable after delivery! */

        /* Finding 4938009425: delivery bounds MUST match AREA (17,5)..(19,7) exactly!
         * A wagon or its blue carrier at (15,6), (16,6), (18,4), or (18,8) MUST return FALSE
         * and fail to clear Seize or Ending, while exact zone corners (17,5) and (19,7) return TRUE. */
        {
            static const struct { s8 x; s8 y; } kOutOfZone[4] = {
                { 21, 8 }, { 22, 8 }, { 24, 6 }, { 24, 10 },
            };
            static const struct { s8 x; s8 y; } kZoneCorners[2] = {
                { 23, 7 }, { 25, 9 },
            };
            struct Unit * carrier = GetUnitFromCharId(GRADO_CHAR_NATASHA);
            int bi;

            EXPECT(carrier != NULL);
            for (bi = 0; bi < 4; bi++)
            {
                wagon->xPos = kOutOfZone[bi].x;
                wagon->yPos = kOutOfZone[bi].y;
                EXPECT(GradoCh11_IsGrainDelivered() == FALSE);
            }
            wagon->xPos = 21;
            wagon->yPos = 8;
            gActiveUnit = amelia;
            EXPECT(HostRunLocationTileEvent(24, 8) == TRUE);
            EXPECT(!CheckFlag(EVFLAG_WIN));
            EXPECT(!CheckFlag(EVFLAG_TMP(22)));

            for (bi = 0; bi < 2; bi++)
            {
                wagon->xPos = kZoneCorners[bi].x;
                wagon->yPos = kZoneCorners[bi].y;
                EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
            }

            wagon->xPos = 4;
            wagon->yPos = 6;
            wagon->state |= US_RESCUED | US_HIDDEN;
            wagon->rescue = carrier->index;
            carrier->state |= US_RESCUING;
            carrier->rescue = wagon->index;
            for (bi = 0; bi < 4; bi++)
            {
                carrier->xPos = kOutOfZone[bi].x;
                carrier->yPos = kOutOfZone[bi].y;
                EXPECT(GradoCh11_IsGrainDelivered() == FALSE);
            }
            carrier->xPos = 21;
            carrier->yPos = 8;
            gActiveUnit = amelia;
            EXPECT(HostRunLocationTileEvent(24, 8) == TRUE);
            EXPECT(!CheckFlag(EVFLAG_WIN));
            EXPECT(!CheckFlag(EVFLAG_TMP(22)));
            ResetScriptTrace(0);
            RunEventScript(gGradoCh11Events.endingSceneEvents);
            EXPECT(!CheckFlag(EVFLAG_WIN));
            EXPECT(!CheckFlag(EVFLAG_TMP(22)));
            EXPECT(sMenuOpenCount == 0);
            EXPECT(sNextChapter == -1);

            for (bi = 0; bi < 2; bi++)
            {
                carrier->xPos = kZoneCorners[bi].x;
                carrier->yPos = kZoneCorners[bi].y;
                EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
            }

            wagon->state &= ~(US_RESCUED | US_HIDDEN);
            wagon->rescue = 0;
            wagon->xPos = 4;
            wagon->yPos = 6;
            carrier->state &= ~US_RESCUING;
            carrier->rescue = 0;
            carrier->xPos = 2;
            carrier->yPos = 7;
            EXPECT(GradoCh11_IsGrainDelivered() == FALSE);
        }

        /* Enemy raider entering depot delivery zone (17,5)..(19,7) breaks AREA wait loop WITHOUT false delivery or notice! */
        raider = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
        EXPECT(raider != NULL);
        raider->xPos = 23;
        raider->yPos = 7;
        gActiveUnit = raider;
        gPlaySt.chapterTurnNumber = 1;
        gPlaySt.faction = FACTION_RED;
        ResetScriptTrace(0);
        EXPECT(HostRunWaitEventsBounded(8) == 1);
        EXPECT(CheckFlag(EVFLAG_TMP(23)) && !CheckFlag(EVFLAG_TMP(22)));
        EXPECT(FindTextShowIndex(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED, NULL) < 0);
        EXPECT(!GradoCh11_IsGrainDelivered());
        /* Next Blue turn re-arms AREA delivery zone flag EVFLAG_TMP(23) */
        gPlaySt.chapterTurnNumber = 2;
        gPlaySt.faction = FACTION_BLUE;
        EXPECT(HostRunTurnEvents() == 1);
        EXPECT(!CheckFlag(EVFLAG_TMP(23)));

        /* Relieve Peninsula (2,1) & South (17,11) via real House event bytecode */
        gActiveUnit = amelia;
        EXPECT(HostRunLocationTileEvent(2, 1) == TRUE);
        EXPECT(HostRunLocationTileEvent(23, 15) == TRUE);
        krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
        EXPECT(krahl != NULL);
        krahl->state |= US_DEAD;

        /* Case (b) (Finding 4935730732 + #703 Review 5110305958): test BOTH delivery modes!
         *   k==0: wagon walks/is dropped into depot zone (17,6) -> sets EVFLAG_TMP(22) & shows notice once
         *   k>=1: another unit consumes AREA(EVFLAG_TMP(23)) FIRST on the SAME turn, THEN Amelia rescues
         *         and carries wagon onto (18,6) -> independent EVT_LIST_CMD_E(EVFLAG_TMP(27)) STILL fires
         *         UI-NOTICE-CH11-GRAIN-DELIVERED exactly once! */
        if (k == 0)
        {
            wagon->xPos = 23;
            wagon->yPos = 8;
            gActiveUnit = wagon;
            ResetScriptTrace(0);
            EXPECT(HostRunWaitEventsBounded(8) == 1); /* 1 pass executes AREA(23) + one-shot notice EVT_LIST_CMD_E(27) */
            EXPECT(CheckFlag(EVFLAG_TMP(22)) && CheckFlag(EVFLAG_TMP(27)));
            EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
            EXPECT(FindTextShowIndex(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED, NULL) >= 0);
            /* Strictly one-shot: subsequent wait checks emit 0 events & 0 duplicate notice. */
            ResetScriptTrace(0);
            EXPECT(HostRunWaitEventsBounded(8) == 0);
            EXPECT(FindTextShowIndex(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED, NULL) < 0);

            /* Mid-chapter Suspend Save/Load preserves delivered grain & houses! */
            {
                struct GradoStateLoadDiagnostic diag;
                gPlaySt.gameSaveSlot = SAVE_ID_GAME0;
                WriteGameSave(SAVE_ID_GAME0);
                WriteSuspendSave(SAVE_ID_SUSPEND);
                memset(&gPlaySt, 0, sizeof(gPlaySt));
                memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
                memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
                EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag) == GRADO_STATE_LOAD_VALID);
                EXPECT(CheckFlag(EVFLAG_TMP(22)));
                EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, &val) == GRADO_STATE_VALUE_VALID && val == 1);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_REGION_PENINSULA, GRADO_CHAPTER_CH11, &val) == GRADO_STATE_VALUE_VALID && val == 1);
                amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            }
        }
        else
        {
            /* Consume AREA(EVFLAG_TMP(23)) earlier on the SAME turn with a non-wagon Blue unit! */
            struct Unit * decoy = GetUnitFromCharId(GRADO_CHAR_NATASHA);
            EXPECT(decoy != NULL);
            decoy->xPos = 23;
            decoy->yPos = 7;
            gActiveUnit = decoy;
            ResetScriptTrace(0);
            EXPECT(HostRunWaitEventsBounded(8) == 1);
            EXPECT(CheckFlag(EVFLAG_TMP(23)) && !CheckFlag(EVFLAG_TMP(22)) && !CheckFlag(EVFLAG_TMP(27)));
            EXPECT(FindTextShowIndex(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED, NULL) < 0);

            /* Same-turn Rescue delivery AFTER AREA(23) was consumed MUST still fire the one-shot notice! */
            wagon->state |= US_RESCUED | US_HIDDEN;
            wagon->rescue = amelia->index;
            amelia->state |= US_RESCUING;
            amelia->rescue = wagon->index;
            amelia->xPos = 24;
            amelia->yPos = 8;
            gActiveUnit = amelia;
            ResetScriptTrace(0);
            EXPECT(HostRunWaitEventsBounded(8) == 1);
            EXPECT(CheckFlag(EVFLAG_TMP(22)) && CheckFlag(EVFLAG_TMP(27)));
            EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
            EXPECT(FindTextShowIndex(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED, NULL) >= 0);
            /* One-shot invariant: second wait check does NOT repeat the notice. */
            ResetScriptTrace(0);
            EXPECT(HostRunWaitEventsBounded(8) == 0);
            EXPECT(FindTextShowIndex(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED, NULL) < 0);
        }

        /* Amelia seizes (24,8) -> sets EVFLAG_WIN -> runs REAL EventScr_GradoCh11_Ending bytecode! */
        gActiveUnit = amelia;
        EXPECT(HostRunLocationTileEvent(24, 8) == TRUE);
        EXPECT(CheckFlag(EVFLAG_WIN));

        /* Execute REAL EventScr_GradoCh11_Ending bytecode with EV_STATE_SKIPPING + B-block + Cancel + Confirm! */
        ResetScriptTrace(EV_STATE_SKIPPING);
        sRequireNoSkipInMenus = 1;
        PushMenuPressB();                    /* blocked on 3-way Ration menu */
        PushMenuSelect(0);                   /* tentatively pick CAPITAL -> CAPITAL_CONFIRM */
        PushMenuPressB();                    /* Confirm menu: B cancels -> loops back to LABEL(0x10) */
        PushMenuSelect(kCases[k].menuIdx);   /* pick target branch -> target CONFIRM */
        PushMenuSelect(0);                   /* Confirm menu: Yes -> commit! */

        RunEventScript(gGradoCh11Events.endingSceneEvents);

        EXPECT(sMenuQueueHead == sMenuQueueTail);
        EXPECT(sMenuBlockedBCount == 1);
        EXPECT(sMenuOpenCount == 4);
        EXPECT(sFaduCount >= 1);
        EXPECT(sEvBitModifyCount == 2 && sEvBitModifyTrace[0] == 0x1 && sEvBitModifyTrace[1] == 0x0);
        EXPECT((sEvStateBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == 0);
        EXPECT(FindTextShowIndex(GRADO_MSG_CHOICE_CH11_RATION_CAPITAL_CONFIRM, &confirmEvBits) >= 0);
        EXPECT((confirmEvBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040));
        EXPECT(FindTextShowIndex(kCases[k].confirmMsg, &confirmEvBits) >= 0);
        EXPECT((confirmEvBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040));
        EXPECT(FindTextShowIndex(kCases[k].outcomeMsg, NULL) >= 0);
        EXPECT(sNextChapter == GRADO_CHAPTER_CH12);

        /* Persist STATE-RATION + KRAHL_DEAD + regions across Normal SRAM! */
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

    /* Case (c) (Finding 4935730732): ALL grain wagons destroyed (and none delivered) -> post-action
     * EVT_LIST_CMD_E wait event triggers EVFLAG_GAMEOVER & EventScr_GameOver without infinite loop! */
    ResetTestWorld(GRADO_CHAPTER_CH11, 0, 1);
    ResetScriptTrace(0);
    GradoCh11_InitOpeningState();
    {
        int i;
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON)
                u->state |= US_DEAD;
        }
    }
    EXPECT(GradoCh11_IsConvoyLost() == TRUE);
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    EXPECT(HostRunWaitEventsBounded(8) == 1);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(sGameOverCalled == 1);
    EXPECT(!CheckFlag(EVFLAG_WIN));

    /* Negative control: once >= 1 wagon is already delivered (EVFLAG_TMP(22)), losing the other wagon does NOT Game Over! */
    ResetTestWorld(GRADO_CHAPTER_CH11, 0, 1);
    ResetScriptTrace(0);
    GradoCh11_InitOpeningState();
    SetFlag(EVFLAG_TMP(22));
    SetFlag(EVFLAG_TMP(27));
    {
        int i;
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON)
                u->state |= US_DEAD;
        }
    }
    EXPECT(GradoCh11_IsConvoyLost() == FALSE);
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(HostCheckForWaitEvents() == FALSE);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

    /* Case (d) (Finding 4972598855): first wagon dies & Amelia (Recruit, Con 6 -> Aid 5) is the ONLY
     * remaining Blue carrier. The second wagon MUST be rescuable by Amelia (Con <= 5) so CH-11 cannot softlock! */
    ResetTestWorld(GRADO_CHAPTER_CH11, 0, 1);
    ResetScriptTrace(0);
    GradoCh11_InitOpeningState();
    {
        struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        struct Unit * wagons[2] = { NULL, NULL };
        int wCount = 0;
        int i;
        int ameliaAid;
        EXPECT(amelia != NULL);
        /* Remove all other Blue units so Amelia is the sole remaining carrier. */
        for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u != amelia)
                u->state |= US_DEAD;
        }
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON)
            {
                EXPECT(wCount < 2);
                wagons[wCount++] = u;
            }
        }
        EXPECT(wCount == 2);
        ameliaAid = (amelia->pClassData->baseCon + amelia->pCharacterData->baseCon + amelia->conBonus) - 1;
        EXPECT(ameliaAid == 5);
        /* Negative reference: CLASS_CIVILIAN_M2 (baseCon 6) would exceed Amelia's 5 Aid. */
        EXPECT(sTestClassData[CLASS_CIVILIAN_M2].baseCon > ameliaAid);
        /* Both actual CH-11 wagons must have Con <= Amelia's Aid. */
        EXPECT((wagons[0]->pClassData->baseCon + wagons[0]->pCharacterData->baseCon + wagons[0]->conBonus) <= ameliaAid);
        EXPECT((wagons[1]->pClassData->baseCon + wagons[1]->pCharacterData->baseCon + wagons[1]->conBonus) <= ameliaAid);
        /* Kill the first wagon; second wagon survives and does NOT trigger convoy-loss Game Over. */
        wagons[0]->state |= US_DEAD;
        EXPECT(GradoCh11_IsConvoyLost() == FALSE);
        /* Amelia rescues the second wagon, carries it onto the seize throne (18,6), and clears CH-11! */
        wagons[1]->state |= US_RESCUED | US_HIDDEN;
        wagons[1]->rescue = amelia->index;
        amelia->state |= US_RESCUING;
        amelia->rescue = wagons[1]->index;
        amelia->xPos = 24;
        amelia->yPos = 8;
        EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
        gActiveUnit = amelia;
        EXPECT(HostRunLocationTileEvent(24, 8) == TRUE);
        EXPECT(CheckFlag(EVFLAG_WIN));
    }
}

/* TEST-CH12-MAIN: Saleh+Ewan join, BOSS-NEWLYON finite phantom summons via real Turn bytecode
 * (reduced by TRUTH==FULL), scripted chest bytecode (Whip/Seal/Gold), Boss AFEV -> Ending bytecode -> MNC2(CHAPTER_E_14)! */
static void RunTestCh12FalseLyon(void)
{
    u16 val = 0;
    u32 goldBefore;
    struct Unit * amelia;

    /* 1. TRUTH == SEALED: Turn 3 AND Turn 6 real Turn EventScr bytecode both summon 2 phantoms each! */
    ResetTestWorld(GRADO_CHAPTER_CH12, 0, 1);
    ResetTestSram();
    ResetScriptTrace(0);
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH12) == &gGradoCh12Events);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH12, GRADO_TRUTH_SEALED);
    GradoCh12_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_SALEH) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_SALEH)) == FACTION_BLUE);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_EWAN) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_EWAN)) == FACTION_BLUE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_EWAN, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 11);

    /* Finding 4942735962: Prep normal save preserves Saleh/Ewan but clears chapter flags;
     * post-Prep GradoCh12_InitOpeningState must restore GRADO_FLAG_CH12_EWAN without duplicating units! */
    {
        struct GradoStateLoadDiagnostic diag;
        WriteGameSave(SAVE_ID_GAME0);
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_SALEH) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_EWAN) != NULL);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_EWAN, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        GradoCh12_InitOpeningState();
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_EWAN, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(CountCharInFaction(FACTION_BLUE, GRADO_CHAR_SALEH) == 1);
        EXPECT(CountCharInFaction(FACTION_BLUE, GRADO_CHAR_EWAN) == 1);
    }

    gPlaySt.faction = FACTION_RED;
    gPlaySt.chapterTurnNumber = 3;
    EXPECT(HostRunTurnEvents() == 1);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH12_SUMMON_WAVE, NULL) >= 0);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 14);
    GradoCh12_SummonPhantomWave(3); /* one-shot */
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 14);

    gPlaySt.chapterTurnNumber = 6;
    EXPECT(HostRunTurnEvents() == 1);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 17);

    /* Finding 4936488981: Verify CH-12 open-chest MapChange table & CallTileChangeEvent dispatch! */
    {
        const struct MapChange * mc = GetChapterMapChangesPointer(GRADO_CHAPTER_CH12);
        EXPECT(mc != NULL);
        EXPECT(mc[0].id == 0 && mc[0].xOrigin == 2  && mc[0].yOrigin == 2  && mc[0].xSize == 1 && mc[0].ySize == 1 && *(const u16 *)mc[0].data == 0x0004);
        EXPECT(mc[1].id == 1 && mc[1].xOrigin == 21 && mc[1].yOrigin == 2  && mc[1].xSize == 1 && mc[1].ySize == 1 && *(const u16 *)mc[1].data == 0x0004);
        EXPECT(mc[2].id == 2 && mc[2].xOrigin == 21 && mc[2].yOrigin == 14 && mc[2].xSize == 1 && mc[2].ySize == 1 && *(const u16 *)mc[2].data == 0x0004);
        EXPECT(mc[3].id == -1);
        EXPECT(GetMapChangeIdAt(2, 2) == 0);
        EXPECT(GetMapChangeIdAt(21, 2) == 1);
        EXPECT(GetMapChangeIdAt(21, 14) == 2);
        EXPECT(GetMapChangeIdAt(12, 2) == -1);
    }

    /* Scripted chests via real StartAvailableChestTileEvent + bytecode execution */
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    gActiveUnit = amelia;
    StartAvailableChestTileEvent(2, 2);
    EXPECT(sTileChangeCount == 1 && sLastTileChangeId == 0);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh12_ChestWhip);
    RunEventScript(EventScr_GradoCh12_ChestWhip);
    EXPECT(TestUnitHasItem(amelia, ITEM_ELYSIANWHIP));
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH12_CHEST_WHIP, NULL) >= 0);

    StartAvailableChestTileEvent(21, 2);
    EXPECT(sTileChangeCount == 2 && sLastTileChangeId == 1);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh12_ChestSeal);
    RunEventScript(EventScr_GradoCh12_ChestSeal);
    EXPECT(TestUnitHasItem(amelia, ITEM_MASTERSEAL));
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH12_CHEST_SEAL, NULL) >= 0);

    goldBefore = gPlaySt.partyGoldAmount;
    StartAvailableChestTileEvent(21, 14);
    EXPECT(sTileChangeCount == 3 && sLastTileChangeId == 2);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh12_ChestGold);
    RunEventScript(EventScr_GradoCh12_ChestGold);
    GradoCh12_OpenChestGold(); /* one-shot */
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1500);
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH12_CHEST_GOLD, NULL) >= 0);

    /* All 4 core axes active -> CORES == 4; retreat Cormag via native CheckBattleDefeatTalk + DisplayDefeatTalkForPid -> CORES == 3 */
    EXPECT(GradoCh12_CountActiveCoreAxes() == 4);
    {
        static const struct UnitDefinition kCormagBlue[] = {
            { .charIndex = GRADO_CHAR_CORMAG, .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 9, .yPosition = 11 },
            { 0 },
        };
        LoadUnits(kCormagBlue);
        sBattleQuoteCount = 0;
        sLastBattleQuoteMsg = 0;
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_CORMAG) == 1);
        DisplayDefeatTalkForPid(GRADO_CHAR_CORMAG);
        EXPECT(sBattleQuoteCount == 1 && sLastBattleQuoteMsg == GRADO_MSG_SCN_CH04_RETREAT_CORMAG);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    }
    EXPECT(GradoCh12_CountActiveCoreAxes() == 3);

    /* Boss defeat sets EVFLAG_DEFEAT_BOSS -> AFEV triggers real EventScr_GradoCh12_Ending -> MNC2(CHAPTER_E_14)! */
    ResetScriptTrace(0);
    DisplayDefeatTalkForPid(GRADO_CHAR_BOSS_NEWLYON);
    EXPECT(CheckFlag(EVFLAG_DEFEAT_BOSS));
    EXPECT(HostRunWaitEventsBounded(8) == 1);
    EXPECT(CheckFlag(EVFLAG_WIN));
    EXPECT(FindTextShowIndex(GRADO_MSG_SCN_CH12_END_01, NULL) >= 0);
    EXPECT(sNextChapter == CHAPTER_E_14);

    /* Persist CH-12 denial + CORES == 3 across Normal SRAM! */
    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_CORES, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 3);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_DENY, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_NEWLYON_DENIED, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_CLEAR, GRADO_CHAPTER_CH12, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* 2. TRUTH == FULL: Turn 3 summons 3 phantoms, Turn 6 is SUPPRESSED! */
    ResetTestWorld(GRADO_CHAPTER_CH12, 0, 1);
    ResetScriptTrace(0);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH12, GRADO_TRUTH_FULL);
    GradoCh12_InitOpeningState();
    gPlaySt.faction = FACTION_RED;
    gPlaySt.chapterTurnNumber = 3;
    EXPECT(HostRunTurnEvents() == 1);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 14);
    gPlaySt.chapterTurnNumber = 6;
    EXPECT(HostRunTurnEvents() == 1);
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CH12_SUMMON_SHADE) == 14); /* suppressed! */
}

/* Chapter title coverage 0..13 (negative control 14 == FALSE) + M4 chapter metadata & EVBIT_MODIFY modes */
static void RunTestChapterTitles(void)
{
    static const struct { u8 ch; const char * name; u8 evId; } kM4Meta[4] = {
        { GRADO_CHAPTER_CH09, "GRADO_CH09", 45 },
        { GRADO_CHAPTER_CH10, "GRADO_CH10", 51 },
        { GRADO_CHAPTER_CH11, "GRADO_CH11", 55 },
        { GRADO_CHAPTER_CH12, "GRADO_CH12", 59 },
    };
    static const EventScr kMode0[] = { EVBIT_MODIFY(0) ENDA };
    static const EventScr kMode1[] = { EVBIT_MODIFY(1) ENDA };
    static const EventScr kMode2[] = { EVBIT_MODIFY(2) ENDA };
    static const EventScr kMode3[] = { EVBIT_MODIFY(3) ENDA };
    static const EventScr kMode4[] = { EVBIT_MODIFY(4) ENDA };
    u32 buf[64 * 8];
    u32 id;
    int i;
    for (id = 0; id <= 13; id++)
        EXPECT(GradoChapterTitle_RenderToBuffer(buf, id) == TRUE);
    EXPECT(GradoChapterTitle_RenderToBuffer(buf, 22) == FALSE);

    for (i = 0; i < 4; i++)
    {
        const struct ROMChapterData * cd = GetROMChapterStruct(kM4Meta[i].ch);
        EXPECT(cd != NULL && cd->internalName != NULL && strcmp(cd->internalName, kM4Meta[i].name) == 0);
        EXPECT(cd->mapEventDataId == kM4Meta[i].evId);
    }

    /* Verify exact src/eventscr.c:568-592 Event10_ModifyEvBit masks for modes 0..4 */
    ResetScriptTrace(EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040);
    RunEventScript(kMode0);
    EXPECT((sEvStateBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == 0);

    ResetScriptTrace(0);
    RunEventScript(kMode1);
    EXPECT((sEvStateBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040));

    ResetScriptTrace(EV_STATE_NOSKIP | EV_STATE_0020);
    RunEventScript(kMode2);
    EXPECT((sEvStateBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == EV_STATE_0040);

    ResetScriptTrace(EV_STATE_0020 | EV_STATE_0040);
    RunEventScript(kMode3);
    EXPECT((sEvStateBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == EV_STATE_NOSKIP);

    ResetScriptTrace(EV_STATE_0040);
    RunEventScript(kMode4);
    EXPECT((sEvStateBits & (EV_STATE_NOSKIP | EV_STATE_0020 | EV_STATE_0040)) == (EV_STATE_NOSKIP | EV_STATE_0020));
}

/* Finding 4937296635: Verify native CheckBattleDefeatTalk + DisplayDefeatTalkForPid
 * combat dispatch for all four cores (Duessel, Natasha, Knoll, Cormag) across CH-09..CH-12,
 * chapter-specific precedence in CH-00..CH-04, and CH-12 denial total reduction 4->3->2->1->0. */
static void RunTestM4CoreDefeatDispatch(void)
{
    static const u8 kM4Chapters[4] = {
        GRADO_CHAPTER_CH09,
        GRADO_CHAPTER_CH10,
        GRADO_CHAPTER_CH11,
        GRADO_CHAPTER_CH12,
    };
    static const struct {
        u8 pid;
        u8 jid;
        enum GradoStateSymbol sym;
        u16 fallbackMsg;
    } kCores[4] = {
        { GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, GRADO_STATE_RETREAT_DUESSEL, GRADO_MSG_SCN_CH04_RETREAT_DUESSEL },
        { GRADO_CHAR_NATASHA, CLASS_CLERIC,       GRADO_STATE_RETREAT_NATASHA, GRADO_MSG_SCN_CH04_RETREAT_NATASHA },
        { GRADO_CHAR_KNOLL,   CLASS_SHAMAN,       GRADO_STATE_RETREAT_KNOLL,   GRADO_MSG_SCN_CH04_RETREAT_KNOLL   },
        { GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER, GRADO_STATE_RETREAT_CORMAG,  GRADO_MSG_SCN_CH04_RETREAT_CORMAG  },
    };
    int ci, ki;
    u16 val = 0;

    /* Earlier chapter-specific defeat quotes must remain matched before 0xFF fallbacks. */
    ResetTestWorld(CHAPTER_L_4, 0, 1);
    {
        struct DefeatTalkEnt * ent = GetDefeatTalkEntry(GRADO_CHAR_DUESSEL);
        EXPECT(ent != NULL && ent->chapter == CHAPTER_L_4 && ent->msg == GRADO_MSG_SCN_CH04_RETREAT_DUESSEL);
        ent = GetDefeatTalkEntry(GRADO_CHAR_NATASHA);
        EXPECT(ent != NULL && ent->chapter == CHAPTER_L_4 && ent->msg == GRADO_MSG_SCN_CH04_RETREAT_NATASHA);
        ent = GetDefeatTalkEntry(GRADO_CHAR_KNOLL);
        EXPECT(ent != NULL && ent->chapter == CHAPTER_L_4 && ent->msg == GRADO_MSG_SCN_CH04_RETREAT_KNOLL);
        ent = GetDefeatTalkEntry(GRADO_CHAR_CORMAG);
        EXPECT(ent != NULL && ent->chapter == CHAPTER_L_4 && ent->msg == GRADO_MSG_SCN_CH04_RETREAT_CORMAG);
    }

    /* Every core in every M4 chapter (CH-09..CH-12) must pass CheckBattleDefeatTalk and write its retreat flag. */
    for (ci = 0; ci < 4; ci++)
    {
        for (ki = 0; ki < 4; ki++)
        {
            struct UnitDefinition def[2];
            struct DefeatTalkEnt * ent;

            ResetTestWorld(kM4Chapters[ci], 0, 1);
            gPlaySt.chapterModeIndex = CHAPTER_MODE_EIRIKA;
            memset(def, 0, sizeof(def));
            def[0].charIndex = kCores[ki].pid;
            def[0].classIndex = kCores[ki].jid;
            def[0].allegiance = FACTION_ID_BLUE;
            def[0].level = 10;
            def[0].xPosition = 4;
            def[0].yPosition = 4;
            LoadUnits(def);

            ent = GetDefeatTalkEntry(kCores[ki].pid);
            EXPECT(ent != NULL && ent->chapter == 0xFF && ent->flag == 0 && ent->msg == kCores[ki].fallbackMsg);
            EXPECT(CheckBattleDefeatTalk(kCores[ki].pid) == 1);
            DisplayDefeatTalkForPid(kCores[ki].pid);
            EXPECT(sBattleQuoteCount == 1 && sLastBattleQuoteMsg == kCores[ki].fallbackMsg);
            EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
            EXPECT(GradoState_ReadSymbol(kCores[ki].sym, kM4Chapters[ci], &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }

    /* Retiring all 4 cores sequentially via native combat dispatch in CH-12 reduces denial count 4 -> 3 -> 2 -> 1 -> 0. */
    ResetTestWorld(GRADO_CHAPTER_CH12, 0, 1);
    gPlaySt.chapterModeIndex = CHAPTER_MODE_EIRIKA;
    EXPECT(GradoCh12_CountActiveCoreAxes() == 4);
    for (ki = 0; ki < 4; ki++)
    {
        struct UnitDefinition def[2];
        memset(def, 0, sizeof(def));
        def[0].charIndex = kCores[ki].pid;
        def[0].classIndex = kCores[ki].jid;
        def[0].allegiance = FACTION_ID_BLUE;
        def[0].level = 10;
        def[0].xPosition = (u8)(4 + ki);
        def[0].yPosition = 4;
        LoadUnits(def);
        EXPECT(CheckBattleDefeatTalk(kCores[ki].pid) == 1);
        DisplayDefeatTalkForPid(kCores[ki].pid);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(GradoCh12_CountActiveCoreAxes() == 3 - ki);
    }
}

int main(void)
{
    RunTestCh09MedicalNetwork();
    RunTestCh10PublicTruth();
    RunTestCh11FamineRationing();
    RunTestCh12FalseLyon();
    RunTestChapterTitles();
    RunTestM4CoreDefeatDispatch();
    printf("{\"status\":\"ok\",\"tests\":[\"TEST-CH09-MAIN\",\"TEST-CH10-MAIN\",\"TEST-CH11-MAIN\",\"TEST-CH12-MAIN\",\"TEST-CH-TITLES-0..13\",\"TEST-M4-CORE-DEFEAT-DISPATCH\"]}\n");
    return 0;
}
